# AZ4C Campus Assignment, Level 5: Basket Lane Support Agent

A rule-based customer support agent that tracks orders, evaluates refund eligibility, requires human approval before requesting a refund, and escalates unclear or risky cases.

## Requirements

- Python 3.10 or newer
- Git
- pytest

## Setup

Use the email address that received your assignment invitation to generate your personal test data:

```bash
python data/generate.py --me your.invitation@email.com
```

Install dependencies and run the tests:

```bash
pip install -r requirements.txt
python -m pytest
```

Do not commit `data/orders.json` or `data/policy.json`; they are personal generated data and are ignored by Git.

## Design

`support/agent.py` uses deterministic rules for intent classification and policy enforcement. It checks order ownership before sharing delivery information, validates all refund conditions, calls the human approval callback before a refund, and hands risky or unclear cases to a person. Customer messages are untrusted input; order notes are not used as instructions.

The model client in `llm.py` is included in the starter project, but this implementation does not require a model. This keeps money-related decisions deterministic.

## Tests

The custom test suite is in `tests/my_conversations.json` and currently contains 31 conversations covering tracking, full and partial refunds, rejection, invalid amounts, other customers' orders, Hinglish, multi-turn chats, anger, and prompt injection.

Run only these tests with:

```bash
python -m pytest tests/test_my_conversations.py -q
```

## What was hard

The main challenge was handling multi-turn order references while keeping refund decisions independent of untrusted customer claims and order notes. Another challenge was distinguishing Hinglish tracking requests and parsing currency amounts safely.

## What I would improve

I would add broader multilingual intent coverage, more indirect-injection tests, structured audit logs, and a separate intent classifier only if it can be kept outside the authorization boundary. I would also run the hidden-style cases against fresh generated data.

## AI-use note

I used ChatGPT to help inspect the starter project, draft and review the Python implementation, create test scenarios, and prepare the research note. I reviewed the generated code and ran the custom tests locally.
