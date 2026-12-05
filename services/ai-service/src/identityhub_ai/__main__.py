"""Classify a synthetic ticket from standard input."""

import asyncio
import sys

from identityhub_ai.classification_limits import ClassificationLimits
from identityhub_ai.fake_provider import FakeProvider
from identityhub_ai.ticket_classifier import TicketClassifier


def main() -> None:
    if sys.argv[1:]:
        raise SystemExit("The simulated CLI accepts ticket text on standard input only.")

    limits = ClassificationLimits()
    # One extra character lets request validation detect an oversized ticket.
    ticket = sys.stdin.read(limits.max_user_input_chars + 1)
    provider = FakeProvider(
        '{"category":"OTHER","priority":"LOW","summary":"Simulated classification fixture."}'
    )
    classifier = TicketClassifier(provider, company_policy="Use LOW for routine issues.", limits=limits)
    result = asyncio.run(classifier.classify(ticket))

    print("Simulation: FakeProvider returned a fixed fixture.", file=sys.stderr)
    print(result.model_dump_json())


if __name__ == "__main__":
    main()
