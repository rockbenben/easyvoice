"""Per-app page registry. Progress and cancellation never wait for generation."""
from contextlib import contextmanager
from dataclasses import dataclass, field
import threading
import time
from uuid import UUID


class MissingProject(Exception):
    pass


class PageBusy(Exception):
    pass


@dataclass
class Page:
    lock: threading.Lock = field(default_factory=threading.Lock)
    stop: threading.Event = field(default_factory=threading.Event)
    updated: float = field(default_factory=time.monotonic)
    project: dict | None = None
    progress: dict = field(default_factory=dict)

    def current(self):
        if not self.project:
            raise MissingProject
        return self.project


class Sessions:
    def __init__(self):
        self._pages: dict[UUID, Page] = {}
        self._registry = threading.Lock()

    def progress(self, key):
        with self._registry:
            page = self._pages.get(key)
            return page.progress if page and page.lock.locked() else {}

    def stop(self, key):
        with self._registry:
            page = self._pages.get(key)
            if page and page.lock.locked():
                page.stop.set()

    @contextmanager
    def writing(self, key):
        with self._registry:
            now = time.monotonic()
            for old, page in list(self._pages.items()):
                if now - page.updated > 86400 and not page.lock.locked():
                    del self._pages[old]
            page = self._pages.setdefault(key, Page())
            if not page.lock.acquire(blocking=False):
                raise PageBusy
            page.stop.clear()
            page.progress = {}
        try:
            yield page
        finally:
            page.updated = time.monotonic()
            page.lock.release()
