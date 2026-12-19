"""Opt-in local candidate history. Only parsed findings, never requests or credentials."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from threading import Lock
from typing import TextIO

from lgtmaybe.core.models import ReviewFinding, Severity

from .redact import redact


class CandidateAudit:
    def __init__(
        self, stream: TextIO, *, shadow: str | None = None, prior: tuple[ReviewFinding, ...] = ()
    ) -> None:
        self.prior = prior
        self.shadow = shadow
        self.stream = stream
        self.lock = Lock()
        self.count = 0
        self.optional: set[int] = set()

    def optional_positions(self, findings: Sequence[ReviewFinding]) -> list[int]:
        return [
            i
            for i, f in enumerate(findings)
            if f._audit_id in self.optional
            and f.severity in (Severity.info, Severity.low, Severity.medium)
        ]

    def emit(self, event: str, **data: object) -> None:
        if self.shadow is not None:
            data = {"check": self.shadow, "record": {"event": event, **data}}
            event = "shadow"
        row = json.dumps({"schema_version": 1, "event": event, **data})
        with self.lock:
            self.stream.write(row + "\n")
            self.stream.flush()

    def candidates(self, findings: Sequence[ReviewFinding], lens: str) -> None:
        for finding in findings:
            with self.lock:
                self.count += 1
                finding._audit_id = self.count
            fields = finding.model_dump(mode="json")
            self.emit(
                "candidate",
                id=finding._audit_id,
                lens=redact(lens),
                finding={k: redact(v) if isinstance(v, str) else v for k, v in fields.items()},
            )


# The command owns the file. _Run carries the same writer into worker threads.
current_audit: ContextVar[CandidateAudit | None] = ContextVar("candidate_audit", default=None)


def checkpoint(stage: str, findings: Sequence[ReviewFinding]) -> None:
    if (audit := current_audit.get()) is not None:
        audit.emit(
            "stage", stage=stage, ids=[f._audit_id for f in findings if f._audit_id is not None]
        )


def _private_file(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)


@contextmanager
def capture(path: Path | None) -> Iterator[CandidateAudit | None]:
    if path is None:
        yield None
        return
    with open(path, "x", encoding="utf-8", opener=_private_file) as stream:
        audit = CandidateAudit(stream)
        token = current_audit.set(audit)
        try:
            audit.emit("run_started")
            yield audit
        finally:
            current_audit.reset(token)
