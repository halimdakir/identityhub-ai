"""Classify a synthetic ticket from standard input."""

import argparse
import asyncio
import sys

from identityhub_ai.classification_limits import ClassificationLimits
from identityhub_ai.errors import ClassificationError, InvalidInputError
from identityhub_ai.fake_provider import FakeProvider
from identityhub_ai.ticket_classifier import TicketClassifier


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # Argparse's default error can include the user's raw argument text.
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid command arguments. Run with --help.\n")


def main() -> int:
    parser = _ArgumentParser(
        prog="identityhub_ai",
        description="Read a synthetic ticket from standard input.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--provider", choices=("fake", "ollama"), default="fake",
        help="fake returns a fixed simulation (default). ollama is reserved for local inference.",
    )
    args = parser.parse_args()
    if args.provider == "ollama":
        print("The Ollama provider is unavailable in this version.", file=sys.stderr)
        return 2

    limits = ClassificationLimits()
    # One extra character lets request validation detect an oversized ticket.
    try:
        ticket = sys.stdin.read(limits.max_user_input_chars + 1)
    except (OSError, UnicodeError):
        print("Unable to read ticket text from standard input.", file=sys.stderr)
        return 2
    provider = FakeProvider(
        '{"category":"OTHER","priority":"LOW","summary":"Simulated classification fixture."}'
    )
    classifier = TicketClassifier(provider, company_policy="Use LOW for routine issues.", limits=limits)
    try:
        result = asyncio.run(classifier.classify(ticket))
    except InvalidInputError:
        print("Ticket classification input is invalid.", file=sys.stderr)
        return 2
    except ClassificationError:
        print("Ticket classification failed.", file=sys.stderr)
        return 1

    print("Simulation: FakeProvider returned a fixed fixture.", file=sys.stderr)
    print(result.model_dump_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
