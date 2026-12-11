"""The download manager: every download, the queues and their schedules.

* "Start now" downloads (queue == "") start at once.
* A queue holds downloads that wait their turn: it runs up to ``max_concurrent`` of them at a
  time, in order, while it is started. A schedule starts and stops it on chosen days and times.
* When everything finishes, an optional action runs: quit the app, sleep or shut down.

The manager never touches the interface. It reports through two callbacks (``on_change`` for
any item, ``on_finished`` for an item that ended) and the interface reads ``snapshot()``.
"""
from __future__ import annotations

import os
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Callable, Optional

from .engine import Downloader, TokenBucket
from .models import ACTIVE, DownloadItem, Status

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


@dataclass
class Queue:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = "Queue"
    max_concurrent: int = 2
    running: bool = False
    schedule_enabled: bool = False
    start_time: str = "02:00"        # HH:MM
    stop_time: str = ""              # HH:MM, "" = run until the queue is empty
    days: list[str] = field(default_factory=lambda: list(DAYS))
    when_done: str = "nothing"       # nothing | quit | sleep | shutdown

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Queue":
        q = cls()
        for k, v in d.items():
            if hasattr(q, k):
                setattr(q, k, v)
        q.max_concurrent = max(1, min(16, int(q.max_concurrent or 1)))
        q.days = [x for x in (q.days or []) if x in DAYS]
        return q


def _hm(t: time.struct_time) -> str:
    return time.strftime("%H:%M", t)


class DownloadManager:
    def __init__(self, settings, on_change: Optional[Callable[[DownloadItem], None]] = None,
                 on_finished: Optional[Callable[[DownloadItem, bool], None]] = None,
                 on_all_done: Optional[Callable[[str], None]] = None,
                 video_runner: Optional[Callable[[DownloadItem, "Job"], bool]] = None):
        self.settings = settings
        self.on_change = on_change
        self.on_finished = on_finished
        self.on_all_done = on_all_done
        self.video_runner = video_runner
        self.global_bucket = TokenBucket(self._global_limit())
        self.items: list[DownloadItem] = []
        self.queues: list[Queue] = [Queue(id="main", name="Main queue", max_concurrent=3)]
        self.after_all: str = "nothing"          # one-shot: nothing | quit | sleep | shutdown
        self._jobs: dict[str, Job] = {}
        self._lock = threading.RLock()
        self._ticker: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._fired: set[str] = set()            # schedule events already fired this minute
        self._had_work = False

    # -- settings ----------------------------------------------------------------------------
    def _global_limit(self) -> int:
        s = self.settings
        return int(s["global_speed_limit"]) if s["speed_limiter_on"] else 0

    def apply_settings(self) -> None:
        self.global_bucket.set_rate(self._global_limit())
        self.pump()

    # -- lookup ------------------------------------------------------------------------------
    def get(self, item_id: str) -> Optional[DownloadItem]:
        with self._lock:
            for it in self.items:
                if it.id == item_id:
                    return it
        return None

    def queue(self, qid: str) -> Optional[Queue]:
        for q in self.queues:
            if q.id == qid:
                return q
        return None

    def is_running(self, item: DownloadItem) -> bool:
        return item.id in self._jobs

    # -- adding ------------------------------------------------------------------------------
    def add(self, item: DownloadItem, start: bool = True) -> DownloadItem:
        """start=True: start now (or when its queue runs). start=False: add it paused."""
        with self._lock:
            if item.queue and not self.queue(item.queue):
                item.queue = "main"
            item.order = time.time()
            item.status = Status.QUEUED if start else Status.PAUSED
            self.items.append(item)
        self._changed(item)
        self.pump()
        return item

    def restore(self, items: list[DownloadItem], queues: list[Queue]) -> None:
        """Load saved downloads. Anything that was running comes back paused or queued."""
        with self._lock:
            if queues:
                self.queues = queues
                if not self.queue("main"):
                    self.queues.insert(0, Queue(id="main", name="Main queue", max_concurrent=3))
            for q in self.queues:
                if not q.schedule_enabled:
                    q.running = False
            for it in items:
                if it.status in ACTIVE:
                    it.status = Status.QUEUED if self.settings["resume_on_start"] else Status.PAUSED
                elif it.status == Status.QUEUED and not it.queue and not self.settings["resume_on_start"]:
                    it.status = Status.PAUSED
                it.speed, it.eta, it.active_connections = 0.0, -1, 0
            self.items = items
        self.pump()

    # -- running -----------------------------------------------------------------------------
    def pump(self) -> None:
        """Start whatever may start now."""
        with self._lock:
            starting: list[DownloadItem] = []
            # Start-now downloads: always, up to the global cap.
            cap = max(1, int(self.settings["max_concurrent"]))
            running_now = sum(1 for i in self._jobs.values() if not i.item.queue)
            for it in sorted(self.items, key=lambda x: x.order):
                if it.status == Status.QUEUED and not it.queue and it.id not in self._jobs:
                    if running_now >= cap:
                        break
                    starting.append(it)
                    running_now += 1
            # Queues: in order, up to each queue's own cap, while the queue runs.
            for q in self.queues:
                if not q.running:
                    continue
                active = sum(1 for j in self._jobs.values() if j.item.queue == q.id)
                waiting = [i for i in self.items if i.queue == q.id and i.id not in self._jobs
                           and i.status == Status.QUEUED]
                for it in sorted(waiting, key=lambda x: x.order):
                    if active >= q.max_concurrent:
                        break
                    starting.append(it)
                    active += 1
            for it in starting:
                self._start_locked(it)
            if self._jobs:
                self._had_work = True

    def _start_locked(self, item: DownloadItem) -> None:
        job = Job(self, item)
        self._jobs[item.id] = job
        item.status = Status.DOWNLOADING
        item.error = ""
        job.start()

    def _job_ended(self, item: DownloadItem, ok: bool) -> None:
        with self._lock:
            self._jobs.pop(item.id, None)
        self._changed(item)
        if self.on_finished:
            try:
                self.on_finished(item, ok)
            except Exception:  # noqa: BLE001
                pass
        self.pump()
        self._check_done(item)

    def _check_done(self, item: DownloadItem) -> None:
        with self._lock:
            # A queue that ran dry: stop it and run its action.
            if item.queue:
                q = self.queue(item.queue)
                if q and q.running and not any(
                        i.queue == q.id and i.status in (Status.QUEUED, Status.DOWNLOADING, Status.VERIFYING)
                        for i in self.items) and not any(j.item.queue == q.id for j in self._jobs.values()):
                    q.running = False
                    if q.when_done != "nothing" and self.on_all_done:
                        self.on_all_done(q.when_done)
            if self._jobs or any(i.status == Status.QUEUED and not i.queue for i in self.items):
                return
            action = self.after_all
            if action != "nothing" and self._had_work:
                self.after_all = "nothing"
                self._had_work = False
                if self.on_all_done:
                    self.on_all_done(action)

    def _changed(self, item: DownloadItem) -> None:
        if self.on_change:
            try:
                self.on_change(item)
            except Exception:  # noqa: BLE001
                pass

    # -- actions -----------------------------------------------------------------------------
    def resume(self, item: DownloadItem) -> None:
        if item.id in self._jobs or item.status == Status.COMPLETED:
            return
        item.status = Status.QUEUED
        item.error = ""
        if item.queue:
            # Resuming one download of a queue starts it now, outside the queue's turn.
            item.queue = ""
        self._changed(item)
        self.pump()

    def pause(self, item: DownloadItem) -> None:
        job = self._jobs.get(item.id)
        if job:
            job.pause()
        elif item.status == Status.QUEUED:
            item.status = Status.PAUSED
            self._changed(item)

    def pause_all(self) -> None:
        for it in list(self.items):
            if it.status in (Status.QUEUED, Status.DOWNLOADING, Status.VERIFYING):
                self.pause(it)
        for q in self.queues:
            q.running = False

    def resume_all(self) -> None:
        for it in list(self.items):
            if it.status in (Status.PAUSED, Status.ERROR) and not it.queue:
                self.resume(it)

    def remove(self, item: DownloadItem, delete_file: bool = False) -> None:
        job = self._jobs.get(item.id)
        if job:
            job.cancel()
            job.thread.join(timeout=10)
        with self._lock:
            self.items = [i for i in self.items if i.id != item.id]
        paths = [item.part_path, item.state_path, item.state_path + ".tmp"]
        if delete_file and item.status == Status.COMPLETED:
            paths.append(item.dest_path)
        if item.status != Status.COMPLETED or delete_file:
            for p in paths:
                try:
                    os.remove(p)
                except OSError:
                    pass

    def redownload(self, item: DownloadItem) -> None:
        job = self._jobs.get(item.id)
        if job:
            job.cancel()
            job.thread.join(timeout=10)
        for p in (item.part_path, item.state_path):
            try:
                os.remove(p)
            except OSError:
                pass
        item.segments, item.downloaded, item.retries = [], 0, 0
        item.completed_at = 0.0
        item.status = Status.QUEUED
        self._changed(item)
        self.pump()

    def refresh_url(self, item: DownloadItem, url: str) -> None:
        """A new link for the same file (an expired one): keeps every byte already here."""
        was_running = item.id in self._jobs
        if was_running:
            self._jobs[item.id].pause()
            self._jobs[item.id].thread.join(timeout=15)
        item.url = url
        item.error = ""
        if item.status == Status.ERROR or was_running:
            item.status = Status.QUEUED
        self._changed(item)
        self.pump()

    def set_speed_limit(self, item: DownloadItem, rate: int) -> None:
        item.speed_limit = int(rate or 0)
        job = self._jobs.get(item.id)
        if job and job.downloader:
            job.downloader.set_speed_limit(item.speed_limit)
        self._changed(item)

    def set_connections(self, item: DownloadItem, n: int) -> None:
        item.connections = max(1, min(32, int(n)))
        job = self._jobs.get(item.id)
        if job and job.downloader:
            job.downloader.set_connections(item.connections)
        self._changed(item)

    def move(self, item: DownloadItem, direction: str) -> None:
        """Reorder within the same queue: up, down, top, bottom."""
        with self._lock:
            peers = sorted([i for i in self.items if i.queue == item.queue], key=lambda x: x.order)
            idx = peers.index(item)
            if direction == "top":
                item.order = peers[0].order - 1
            elif direction == "bottom":
                item.order = peers[-1].order + 1
            elif direction == "up" and idx > 0:
                item.order, peers[idx - 1].order = peers[idx - 1].order, item.order
            elif direction == "down" and idx < len(peers) - 1:
                item.order, peers[idx + 1].order = peers[idx + 1].order, item.order
        self._changed(item)

    def set_queue(self, item: DownloadItem, qid: str) -> None:
        if qid and not self.queue(qid):
            return
        item.queue = qid
        item.order = time.time()
        if qid and item.status in (Status.PAUSED, Status.ERROR) and item.id not in self._jobs:
            item.status = Status.QUEUED     # in a queue, it waits for the queue's turn
        self._changed(item)
        self.pump()

    # -- queues ------------------------------------------------------------------------------
    def start_queue(self, qid: str) -> None:
        q = self.queue(qid)
        if not q:
            return
        q.running = True
        for it in self.items:
            if it.queue == qid and it.status == Status.PAUSED:
                it.status = Status.QUEUED
                self._changed(it)
        self.pump()

    def stop_queue(self, qid: str) -> None:
        q = self.queue(qid)
        if not q:
            return
        q.running = False
        for job in list(self._jobs.values()):
            if job.item.queue == qid:
                job.pause()
        for it in self.items:
            if it.queue == qid and it.status == Status.QUEUED:
                it.status = Status.PAUSED
                self._changed(it)

    def save_queue(self, data: dict) -> Queue:
        with self._lock:
            q = self.queue(str(data.get("id") or ""))
            if q is None:
                q = Queue.from_dict({k: v for k, v in data.items() if k != "id"})
                self.queues.append(q)
            else:
                running = q.running
                for k, v in Queue.from_dict(data).to_dict().items():
                    if k not in ("id", "running"):
                        setattr(q, k, v)
                q.running = running
        return q

    def delete_queue(self, qid: str) -> None:
        if qid == "main":
            return
        self.stop_queue(qid)
        with self._lock:
            self.queues = [q for q in self.queues if q.id != qid]
            for it in self.items:
                if it.queue == qid:
                    it.queue = "main"

    # -- scheduler ---------------------------------------------------------------------------
    def start(self) -> None:
        if self._ticker and self._ticker.is_alive():
            return
        self._stop.clear()
        self._ticker = threading.Thread(target=self._tick_loop, daemon=True, name="deskget-scheduler")
        self._ticker.start()

    def stop(self) -> None:
        self._stop.set()
        for job in list(self._jobs.values()):
            job.pause()
        for job in list(self._jobs.values()):
            job.thread.join(timeout=15)

    def _tick_loop(self) -> None:
        while not self._stop.wait(5):
            try:
                self.scheduler_tick(time.localtime())
            except Exception:  # noqa: BLE001 - the scheduler must keep running
                pass

    def scheduler_tick(self, now: time.struct_time) -> None:
        hm = _hm(now)
        day = DAYS[now.tm_wday]
        stamp = time.strftime("%Y-%m-%d %H:%M", now)
        for q in list(self.queues):
            if not q.schedule_enabled or day not in q.days:
                continue
            if hm == q.start_time and f"{q.id}+{stamp}" not in self._fired:
                self._fired.add(f"{q.id}+{stamp}")
                self.start_queue(q.id)
            if q.stop_time and hm == q.stop_time and f"{q.id}-{stamp}" not in self._fired:
                self._fired.add(f"{q.id}-{stamp}")
                self.stop_queue(q.id)
        if len(self._fired) > 500:
            self._fired = {k for k in self._fired if k.endswith(stamp)}

    # -- numbers -----------------------------------------------------------------------------
    def total_speed(self) -> float:
        return sum(j.item.speed for j in list(self._jobs.values()))


class Job:
    """One running download: its thread and the engine (or the video runner) inside it."""

    def __init__(self, manager: DownloadManager, item: DownloadItem):
        self.manager = manager
        self.item = item
        self.downloader: Optional[Downloader] = None
        self.paused = threading.Event()
        self.cancelled = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name=f"deskget-job-{item.id}")

    def start(self) -> None:
        self.thread.start()

    def pause(self) -> None:
        self.paused.set()
        if self.downloader:
            self.downloader.pause()

    def cancel(self) -> None:
        self.cancelled.set()
        if self.downloader:
            self.downloader.cancel()

    def _run(self) -> None:
        m, item, s = self.manager, self.item, self.manager.settings
        ok = False
        try:
            if item.kind == "video" and m.video_runner is not None:
                ok = m.video_runner(item, self)
            else:
                self.downloader = Downloader(
                    item, on_progress=m._changed, global_bucket=m.global_bucket,
                    proxy=str(s["proxy"] or ""), user_agent=str(s["user_agent"] or ""),
                    max_retries=int(s["max_retries"]), on_exists=str(s["on_exists"]))
                if self.paused.is_set():
                    self.downloader.pause()
                if self.cancelled.is_set():
                    self.downloader.cancel()
                ok = self.downloader.run()
        except Exception as exc:  # noqa: BLE001
            item.status = Status.ERROR
            item.error = f"{type(exc).__name__}: {exc}"
        m._job_ended(item, ok)
