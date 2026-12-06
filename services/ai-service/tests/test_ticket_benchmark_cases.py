import json
from pathlib import Path

from identityhub_ai.classification.ticket_classification import TicketClassification
from identityhub_ai.model_request import ModelRequest


def test_synthetic_benchmark_inputs_and_label_coverage() -> None:
    root = Path(__file__).resolve().parents[3]
    dataset = json.loads((root / "data/synthetic/ticket-classification-v1.json").read_text(encoding="utf-8"))
    cases = dataset["cases"]
    assert len({case["id"] for case in cases}) == len(cases)

    for case in cases:
        ModelRequest(
            instructions="Classify the IT support ticket.",
            company_policy=dataset["company_policy"],
            user_input=case["ticket"],
        )

    fields = TicketClassification.model_json_schema()["properties"]
    assert {case["expected_category"] for case in cases} == set(fields["category"]["enum"])
    assert {case["expected_priority"] for case in cases} == set(fields["priority"]["enum"])
