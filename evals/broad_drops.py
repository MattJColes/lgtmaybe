"""List correctness candidates removed by the broad filter, without exporting their text.

Run `python -m evals.broad_drops review.jsonl` on one private local --audit-jsonl file.
Compare each ID to independent labels. A drop alone says nothing about correctness.
A contradiction event lists candidates even when the check exceeded its token budget.
Its absence can mean an unavailable verifier. Neither case proves a model ran.
"""

import argparse
import json
from collections.abc import Iterable
from pathlib import Path


def broad_drops(lines: Iterable[str]) -> list[dict[str, int | None]]:
    """Compare the two checkpoints around verification and the broad filter."""
    correctness: set[int] = set()
    confidence: dict[int, int | None] = {}
    listed: set[int] = set()
    stages: dict[str, set[int]] = {}
    markers: list[str] = []
    for line in lines:
        row = json.loads(line)
        if row["schema_version"] != 1:
            raise ValueError("Unsupported audit schema")
        event = row["event"]
        if event == "run_started":
            markers.append(event)
        elif event == "candidate" and row["lens"] == "correctness":
            # The candidate's raw category precedes lens stamping. Intent survives broad.
            correctness.add(row["id"])
        elif event == "verdict" and not row["deferred"]:
            confidence[row["id"]] = row["confidence"]
        elif event == "contradiction":
            listed.update(row["candidates"])
        elif event == "stage" and row["stage"] in ("arbitrate", "broad"):
            stages[row["stage"]] = set(row["ids"])
            markers.append(row["stage"])
        elif event == "run_finished":
            markers.append(row["status"])

    if markers != ["run_started", "arbitrate", "broad", "completed"]:
        raise ValueError("Expected one completed review with arbitration and broad checkpoints")
    return [
        {"id": i, "confidence": confidence.get(i), "listed_for_contradiction": i in listed}
        for i in sorted((stages["arbitrate"] - stages["broad"]) & correctness)
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    with parser.parse_args().audit.open(encoding="utf-8") as stream:
        print(json.dumps(broad_drops(stream)))
