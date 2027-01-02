"""Thread-safe background task registry with asyncio SSE fan-out."""

from __future__ import annotations

import asyncio
import json
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import quote

from app.security import publish_file

TERMINAL_STATUSES = {"completed", "error", "cancelled"}


@dataclass
class TaskRecord:
    task_id: str
    kind: str  # "download" | "convert"
    title: str
    url: str
    preset_label: str
    status: str = "queued"  # queued | running | processing | completed | error | cancelled
    stage: str = "En cola..."
    percent: float = 0.0
    speed: str | None = None
    eta: str | None = None
    downloaded_bytes: int | None = None
    total_bytes: int | None = None
    filename: str | None = None
    download_url: str | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    owner_sid: str = field(default="", repr=False)

    # Internal synchronization state (excluded from JSON serialization)
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)
    process: subprocess.Popen[str] | None = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        """Serialize public fields for API & SSE responses."""
        return {
            "task_id": self.task_id,
            "kind": self.kind,
            "title": self.title,
            "url": self.url,
            "preset_label": self.preset_label,
            "status": self.status,
            "stage": self.stage,
            "percent": self.percent,
            "speed": self.speed,
            "eta": self.eta,
            "downloaded_bytes": self.downloaded_bytes,
            "total_bytes": self.total_bytes,
            "filename": self.filename,
            "download_url": self.download_url,
            "error": self.error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class TaskManager:
    """Manages active and recent download/convert tasks and SSE subscribers."""

    def __init__(self, max_history: int = 50) -> None:
        self._lock = threading.RLock()
        self._tasks: dict[str, TaskRecord] = {}
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._max_history = max_history

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Register the FastAPI asyncio event loop for thread-safe SSE notifications."""
        self._loop = loop

    def create_task(
        self,
        *,
        kind: str,
        title: str,
        url: str = "",
        preset_label: str = "",
        owner_sid: str = "",
    ) -> TaskRecord:
        """Create and store a new TaskRecord."""
        task_id = uuid.uuid4().hex[:12]
        record = TaskRecord(
            task_id=task_id,
            kind=kind,
            title=title or "Archivo multimedia",
            url=url,
            preset_label=preset_label,
            owner_sid=owner_sid,
        )
        with self._lock:
            self._tasks[task_id] = record
            self._prune_old_locked()
        return record

    def _prune_old_locked(self) -> None:
        if len(self._tasks) <= self._max_history:
            return
        completed_ids = [
            tid
            for tid, rec in sorted(self._tasks.items(), key=lambda kv: kv[1].created_at)
            if rec.status in TERMINAL_STATUSES
        ]
        while len(self._tasks) > self._max_history and completed_ids:
            oldest_id = completed_ids.pop(0)
            self._tasks.pop(oldest_id, None)
            self._subscribers.pop(oldest_id, None)

    def update_task(self, task_id: str, **fields: Any) -> dict[str, Any] | None:
        """Update task fields atomically and notify SSE subscribers."""
        with self._lock:
            record = self._tasks.get(task_id)
            if record is None:
                return None
            if record.status in TERMINAL_STATUSES:
                return record.to_dict()
            for key, value in fields.items():
                if hasattr(record, key):
                    setattr(record, key, value)
            record.updated_at = time.time()
            snapshot = record.to_dict()
            queues = list(self._subscribers.get(task_id, []))

        self._notify_queues(queues, snapshot)
        return snapshot

    def complete_file(self, task_id: str, source: Path, directory: Path, stem: str, stage: str) -> None:
        """Make publication and completion indivisible with respect to cancel_task."""
        with self._lock:
            record = self._tasks.get(task_id)
            if record is None or record.status in TERMINAL_STATUSES:
                return
            dest, size = publish_file(source, directory, stem)
            self.update_task(
                task_id, status="completed", stage=stage, percent=100.0, speed=None, eta=None,
                downloaded_bytes=size, total_bytes=size, filename=dest.name,
                download_url=f"/api/downloads/{quote(dest.name, safe='')}",
            )

    def set_process(self, task_id: str, process: subprocess.Popen[str] | None) -> None:
        """Attach or clear an active subprocess handle (for FFmpeg cancellation)."""
        with self._lock:
            record = self._tasks.get(task_id)
            if record is not None and (process is None or not record.cancel_event.is_set()):
                record.process = process
                return
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass

    def is_cancelled(self, task_id: str) -> bool:
        """Check whether cancellation was requested for `task_id`."""
        with self._lock:
            record = self._tasks.get(task_id)
            return record.cancel_event.is_set() if record else True

    def cancel_task(self, task_id: str, owner_sid: str | None = None) -> dict[str, Any] | None:
        """Signal cancellation for a running task and terminate any attached subprocess."""
        proc: subprocess.Popen[str] | None = None
        with self._lock:
            record = self._tasks.get(task_id)
            if record is None:
                return None
            if owner_sid is not None and record.owner_sid != owner_sid:
                return None
            if record.status in TERMINAL_STATUSES:
                return record.to_dict()
            record.cancel_event.set()
            proc = record.process
            record.status = "cancelled"
            record.stage = "Cancelado por el usuario"
            record.speed = record.eta = None
            record.updated_at = time.time()
            snapshot = record.to_dict()
            queues = list(self._subscribers.get(task_id, []))

        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass

        self._notify_queues(queues, snapshot)
        return snapshot

    def get_task(self, task_id: str, owner_sid: str | None = None) -> dict[str, Any] | None:
        """Return serialized snapshot of a task or None."""
        with self._lock:
            record = self._tasks.get(task_id)
            if record is None:
                return None
            if owner_sid is not None and record.owner_sid != owner_sid:
                return None
            return record.to_dict()

    def list_tasks(self, owner_sid: str | None = None) -> list[dict[str, Any]]:
        """Return tracked tasks sorted newest first, optionally filtered by owner session."""
        with self._lock:
            records = [
                r
                for r in sorted(self._tasks.values(), key=lambda rec: rec.created_at, reverse=True)
                if owner_sid is None or r.owner_sid == owner_sid
            ]
            return [r.to_dict() for r in records]

    def active_count(self) -> int:
        """Count currently non-terminal tasks."""
        with self._lock:
            return sum(1 for r in self._tasks.values() if r.status not in TERMINAL_STATUSES)

    def _notify_queues(
        self, queues: list[asyncio.Queue[dict[str, Any]]], snapshot: dict[str, Any]
    ) -> None:
        if not queues or self._loop is None or self._loop.is_closed():
            return
        for q in queues:
            try:
                self._loop.call_soon_threadsafe(q.put_nowait, snapshot)
            except RuntimeError:
                pass

    async def subscribe(self, task_id: str) -> AsyncIterator[str]:
        """Async generator yielding Server-Sent Events (SSE) for a task."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        with self._lock:
            record = self._tasks.get(task_id)
            initial = record.to_dict() if record is not None else None
            if initial is not None:
                self._subscribers.setdefault(task_id, []).append(queue)

        if initial is None:
            yield f"data: {json.dumps({'task_id': task_id, 'status': 'error', 'error': 'Tarea no encontrada'})}\n\n"
            return

        try:
            yield f"data: {json.dumps(initial, ensure_ascii=False)}\n\n"
            if initial["status"] in TERMINAL_STATUSES:
                return

            while True:
                try:
                    snapshot = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(snapshot, ensure_ascii=False)}\n\n"
                    if snapshot.get("status") in TERMINAL_STATUSES:
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    current = self.get_task(task_id)
                    if current is None or current["status"] in TERMINAL_STATUSES:
                        if current is not None:
                            yield f"data: {json.dumps(current, ensure_ascii=False)}\n\n"
                        break
        finally:
            with self._lock:
                subs = self._subscribers.get(task_id)
                if subs and queue in subs:
                    subs.remove(queue)


task_manager = TaskManager()
