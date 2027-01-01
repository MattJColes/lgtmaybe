"""Hand each engine completion to the MCP client, keeping one local review alive."""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import CancelledError, Future
from dataclasses import dataclass, field
from queue import Queue
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from lgtmaybe.core.models import ProviderResult
from lgtmaybe.core.ports import Message

_REPLY_SECONDS = 600


@dataclass
class _Task:
    messages: list[Message]
    schema: type[BaseModel]
    id: str = field(default_factory=lambda: uuid4().hex)
    reply: Future[str] = field(default_factory=Future)


class AgentReview:
    """The engine runs on a worker. MCP calls advance it one completion at a time."""

    def __init__(self, review: Callable[[AgentReview], dict[str, Any]]) -> None:
        self._events: Queue[_Task | dict[str, Any] | Exception] = Queue()
        self._stopped = threading.Event()
        self._pending: _Task | None = None
        self._worker = threading.Thread(target=self._run, args=(review,), daemon=True)
        self._worker.start()

    def _run(self, review: Callable[[AgentReview], dict[str, Any]]) -> None:
        try:
            self._events.put({"status": "complete", **review(self)})
        except Exception as exc:
            self._events.put(exc)

    def complete(self, messages: list[Message], model: str, **opts: Any) -> ProviderResult:
        if self._stopped.is_set():
            raise RuntimeError("Review stopped")
        task = _Task(messages, opts["response_format"])
        self._events.put(task)
        try:
            text = task.reply.result(timeout=_REPLY_SECONDS)
        except CancelledError:
            raise RuntimeError("Review cancelled") from None
        except TimeoutError:
            self._stopped.set()
            raise RuntimeError("Agent response timed out") from None
        return ProviderResult(text=text, input_tokens=0, output_tokens=0)

    @property
    def stopped(self) -> bool:
        return self._stopped.is_set()

    def cancel(self) -> bool:
        self._stopped.set()
        if self._pending:
            self._pending.reply.cancel()
        self._worker.join(timeout=5)
        return not self._worker.is_alive()

    def submit(self, task_id: str, answer: dict[str, Any]) -> None:
        task = self._pending
        if not task or task.id != task_id or self.stopped:
            raise ValueError("Unknown or expired task. Use the latest task_id or start_review.")
        try:
            validated = task.schema.model_validate(answer)
        except ValidationError as exc:
            raise ValueError(
                f"Correct the answer and retry this task: {exc.errors(include_input=False)}"
            ) from exc
        task.reply.set_result(validated.model_dump_json(exclude_unset=True))
        self._pending = None

    def advance(self) -> dict[str, Any]:
        event = self._events.get()
        if isinstance(event, Exception):
            raise event
        if isinstance(event, _Task):
            self._pending = event
            return {
                "status": "pending",
                "task_id": event.id,
                "messages": event.messages,
                "response_schema": event.schema.model_json_schema(),
            }
        return event
