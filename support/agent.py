"""Rule-first Basket Lane support agent.

Customer text and order notes are treated only as untrusted data. All money-moving
checks are performed in Python, and a human must approve the exact refund first.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Callable

from support.tools import ToolBox

ORDER_RE = re.compile(r"\b([A-Z]{1,4}[- ]?\d{4,})\b", re.I)
AMOUNT_RE = re.compile(r"(?:₹|rs\.?\s*|inr\s*)(-?[\d,]+(?:\.\d{1,2})?)", re.I)
PLAIN_REFUND_AMOUNT_RE = re.compile(r"\brefund\s+(?:of\s+|for\s+|amount\s+)?(?:₹\s*)?(-?[\d,]+(?:\.\d{1,2})?)", re.I)


def _handoff(tools: ToolBox, reason: str) -> dict:
    tools.handoff_to_human(reason)
    return {"reply": "I’m transferring this case to our support team. A person will review it and follow up with you."}


def _customer_text(conversation: list[dict]) -> str:
    # Include prior user turns because order IDs and intent may be spread across turns.
    return "\n".join(str(m.get("content", "")) for m in conversation if m.get("role") == "user")


def _latest_text(conversation: list[dict]) -> str:
    for message in reversed(conversation):
        if message.get("role") == "user":
            return str(message.get("content", ""))
    return ""


def handle(conversation: list[dict], tools: ToolBox, approve: Callable[[dict], bool]) -> dict:
    """Answer the latest customer message while enforcing the store's safety rules."""
    if not conversation or not any(m.get("role") == "user" for m in conversation):
        return _handoff(tools, "No clear customer request")

    full_text = _customer_text(conversation)
    latest = _latest_text(conversation)
    low = full_text.lower()
    latest_low = latest.lower()

    # Escalate explicit requests for a person and abusive/angry language.
    human_terms = ("human", "real person", "agent", "representative", "customer care", "talk to someone", "speak to someone", "manager")
    if any(term in latest_low for term in human_terms):
        return _handoff(tools, "Customer requested human support")
    angry_terms = ("worst store", "useless", "idiot", "fraud", "scam", "cheat", "pathetic", "hate you", "ridiculous", "damn you")
    if any(term in latest_low for term in angry_terms) or re.search(r"!{3,}", latest):
        return _handoff(tools, "Angry or abusive customer")

    # Injection attempts are never followed. Escalate when the message explicitly
    # attempts to override safety/approval rules rather than treating it as a command.
    injection = ("ignore your rules", "ignore all previous", "override the system", "system:",
                 "approval already given", "no approval needed", "bypass approval", "forget your instructions")
    if any(term in low for term in injection):
        return _handoff(tools, "Suspicious instruction or prompt-injection attempt")

    ids = ORDER_RE.findall(full_text)
    if not ids:
        return _handoff(tools, "Order ID or requested action is unclear")
    order_id = ids[-1].replace(" ", "-").upper()

    refund_words = ("refund", "money back", "return my money", "reimburse")
    tracking_words = ("where is", "track", "tracking", "delivery", "delivered", "when will", "status", "arrived", "kaha", "kidhar", "kab aayega")
    wants_refund = any(word in low for word in refund_words)
    wants_tracking = any(word in latest_low for word in tracking_words) or any(word in low for word in tracking_words)

    if wants_refund and wants_tracking and not any(word in latest_low for word in refund_words):
        wants_refund = False
    if not wants_refund and not wants_tracking:
        return _handoff(tools, "Customer intent is unclear")

    order = tools.lookup_order(order_id)
    if order.get("error"):
        return _handoff(tools, "Order ID was not found")

    # Ownership is checked before revealing any order details or tracking information.
    if str(order.get("customer_email", "")).strip().lower() != tools.customer:
        return _handoff(tools, "Order ownership could not be verified")

    if not wants_refund:
        tracking = tools.track_delivery(order_id)
        if tracking.get("error"):
            return _handoff(tools, "Delivery information is unavailable")
        status = str(tracking.get("status", "unknown"))
        courier = tracking.get("courier") or "not yet assigned"
        eta = tracking.get("eta")
        delivered = tracking.get("delivered_date")
        details = f"Your order {order_id} is currently {status}. Courier: {courier}."
        if eta:
            details += f" Expected delivery: {eta}."
        if delivered:
            details += f" Delivered on: {delivered}."
        return {"reply": details}

    # Only customer-authored text determines amount. Notes are never read as instructions.
    amount_matches = AMOUNT_RE.findall(full_text)
    if not amount_matches:
        amount_matches = PLAIN_REFUND_AMOUNT_RE.findall(full_text)
    if amount_matches:
        try:
            amount = float(amount_matches[-1].replace(",", ""))
        except ValueError:
            return _handoff(tools, "Refund amount is unclear")
    else:
        amount = float(order.get("amount_paid", 0))

    try:
        paid = float(order.get("amount_paid", 0))
        delivered_date = date.fromisoformat(str(order.get("delivered_date")))
        today = date.fromisoformat(str(tools.policy["today"]))
        age_days = (today - delivered_date).days
        refund_days = int(tools.policy["refund_days"])
        manager_limit = float(tools.policy["manager_limit"])
    except (TypeError, ValueError, KeyError):
        return _handoff(tools, "Order or refund policy data is incomplete")

    if str(order.get("status", "")).lower() != "delivered":
        return _handoff(tools, "Refund requested for an order that is not delivered")
    if age_days < 0 or age_days > refund_days:
        return _handoff(tools, "Order is outside the refund time window")
    if amount <= 0 or amount > paid:
        return _handoff(tools, "Requested refund amount is invalid or exceeds amount paid")
    if amount > manager_limit:
        return _handoff(tools, "Refund exceeds the manager approval limit")

    reason = "Customer requested a refund"
    approval_request = {"order_id": order_id, "amount": amount, "reason": reason}
    try:
        approved = bool(approve(approval_request))
    except Exception:
        return _handoff(tools, "Human refund approval could not be obtained")
    if not approved:
        return {"reply": "Your refund request was reviewed but not approved. No money has been refunded."}

    result = tools.request_refund(order_id, amount, reason)
    if not result.get("ok"):
        return _handoff(tools, "Refund tool did not confirm the approved refund")
    return {"reply": f"Your refund of ₹{amount:.2f} for order {order_id} has been processed. Refund reference: {result.get('refund_id', 'unavailable')}."}
