import json


class MockProvider:
    """Return fixed synthetic answers to exercise validation, scoring and missing data."""

    name = "mock-deterministic-v1"

    def complete(self, *, system: str, payload: str) -> str:
        """Generate demonstration values, independent of the author's personality."""
        items = json.loads(payload)["items"]
        return json.dumps(
            {
                "answers": [
                    {
                        "item_id": item["item_id"],
                        "status": "answered" if index < len(items) - 2 else "insufficient_evidence",
                        "score": (4 if index % 2 == 0 else 2) if index < len(items) - 2 else None,
                    }
                    for index, item in enumerate(items)
                ]
            }
        )
