import json
import subprocess
import sys
from io import StringIO
from pathlib import Path

import pytest

from identityhub_ai import __main__ as cli
from identityhub_ai.classification_limits import ClassificationLimits
from identityhub_ai.errors import ProviderError
from identityhub_ai.fake_provider import FakeProvider


def _run_cli(*args: str, ticket: str = "") -> subprocess.CompletedProcess[str]:
    src = Path(__file__).resolve().parents[1] / "src"
    return subprocess.run(
        [sys.executable, "-E", "-s", "-B", "-m", "identityhub_ai", *args],
        cwd=src,
        input=ticket,
        text=True,
        capture_output=True,
        timeout=10,
    )


@pytest.mark.parametrize("args", [(), ("--provider", "fake")])
def test_module_cli_classifies_synthetic_stdin_in_simulation_mode(args: tuple[str, ...]) -> None:
    completed = _run_cli(*args, ticket="The synthetic test laptop has a broken key.\n")

    assert completed.returncode == 0
    assert json.loads(completed.stdout) == {
        "category": "OTHER",
        "priority": "LOW",
        "summary": "Simulated classification fixture.",
    }
    assert completed.stderr.strip() == "Simulation: FakeProvider returned a fixed fixture."


@pytest.mark.parametrize(
    "ticket", ["  \n", "x" * (ClassificationLimits().max_user_input_chars + 1)],
    ids=["blank", "oversized"],
)
def test_invalid_ticket_leaves_stdout_empty(ticket: str) -> None:
    completed = _run_cli(ticket=ticket)

    assert completed.returncode == 2
    assert completed.stdout == ""
    assert completed.stderr.strip() == "Ticket classification input is invalid."


@pytest.mark.parametrize("args", [
    ("--provider", "private-argument-marker"),
    ("private-argument-marker",),
])
def test_invalid_arguments_are_not_echoed(args: tuple[str, ...]) -> None:
    completed = _run_cli(*args)

    assert completed.returncode == 2
    assert completed.stdout == ""
    assert completed.stderr.endswith("Invalid command arguments. Run with --help.\n")
    assert "private-argument-marker" not in completed.stderr


def test_selecting_unavailable_ollama_does_not_run_the_fake() -> None:
    completed = _run_cli("--provider", "ollama", ticket="Synthetic ticket")

    assert completed.returncode == 2
    assert completed.stdout == ""
    assert completed.stderr.strip() == "The Ollama provider is unavailable in this version."


def test_provider_failure_has_fixed_diagnostic(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    provider = FakeProvider(error_type=ProviderError)
    monkeypatch.setattr(cli, "FakeProvider", lambda response: provider)
    monkeypatch.setattr(sys, "argv", ["identityhub_ai"])
    monkeypatch.setattr(sys, "stdin", StringIO("Synthetic ticket"))

    assert cli.main() == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "Ticket classification failed.\n"
    assert provider.call_count == 1
