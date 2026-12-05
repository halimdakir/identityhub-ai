import json
import subprocess
import sys
from pathlib import Path


def test_module_cli_classifies_synthetic_stdin_in_simulation_mode() -> None:
    src = Path(__file__).resolve().parents[1] / "src"
    completed = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "-m", "identityhub_ai"],
        cwd=src,
        input="The synthetic test laptop has a broken key.\n",
        text=True,
        capture_output=True,
        timeout=10,
        check=True,
    )

    assert json.loads(completed.stdout) == {
        "category": "OTHER",
        "priority": "LOW",
        "summary": "Simulated classification fixture.",
    }
    assert completed.stderr.strip() == "Simulation: FakeProvider returned a fixed fixture."
