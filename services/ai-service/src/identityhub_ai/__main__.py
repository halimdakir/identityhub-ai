"""Classify a synthetic ticket from standard input."""

import argparse
import asyncio
import sys

from identityhub_ai.classification.ticket_classifier import TicketClassifier
from identityhub_ai.classification_limits import ClassificationLimits
from identityhub_ai.errors import ClassificationError, InvalidInputError
from identityhub_ai.providers.fake_provider import FakeProvider
from identityhub_ai.providers.ollama_config import OllamaConfig


_OLLAMA_TIMEOUT_SECONDS = 35
_POLICY = (
    "Use HIGH when a whole team is blocked, MEDIUM when one person is blocked, "
    "and LOW for routine questions or issues with a working alternative."
)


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
        help="fake returns a fixed simulation (default). ollama runs local inference.",
    )
    args = parser.parse_args()
    limits = ClassificationLimits()
    if args.provider == "ollama":
        try:
            from identityhub_ai.providers.ollama_provider import OllamaProvider
        except ModuleNotFoundError as error:
            if error.name != "httpx":
                raise
            print("The Ollama provider requires the optional HTTPX dependency.", file=sys.stderr)
            return 2
        config = OllamaConfig()
        classifier = TicketClassifier(
            OllamaProvider(config), _POLICY, limits, provider_timeout_seconds=_OLLAMA_TIMEOUT_SECONDS,
        )
        notice = f"Local inference: Ollama used {config.model}."
    else:
        provider = FakeProvider(
            '{"category":"OTHER","priority":"LOW","summary":"Simulated classification fixture."}'
        )
        classifier = TicketClassifier(provider, _POLICY, limits)
        notice = "Simulation: FakeProvider returned a fixed fixture."

    # One extra character lets request validation detect an oversized ticket.
    try:
        ticket = sys.stdin.read(limits.max_user_input_chars + 1)
    except (OSError, UnicodeError):
        print("Unable to read ticket text from standard input.", file=sys.stderr)
        return 2
    try:
        result = asyncio.run(classifier.classify(ticket))
    except InvalidInputError:
        print("Ticket classification input is invalid.", file=sys.stderr)
        return 2
    except ClassificationError:
        print("Ticket classification failed.", file=sys.stderr)
        return 1

    print(notice, file=sys.stderr)
    print(result.model_dump_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
