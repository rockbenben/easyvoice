from uuid import uuid4

import pytest

from app.sessions import MissingProject, PageBusy, Sessions


def test_stop_is_scoped_to_active_write_and_resets_after_failure():
    sessions = Sessions()
    other = Sessions()
    key = uuid4()
    with pytest.raises(RuntimeError):
        with sessions.writing(key) as page:
            page.progress = {"done": 2}
            with pytest.raises(PageBusy):
                with sessions.writing(key):
                    pytest.fail("concurrent write acquired the page")
            assert sessions.progress(key) == {"done": 2}
            other.stop(key)
            assert not page.stop.is_set()
            sessions.stop(key)
            assert page.stop.is_set()
            raise RuntimeError("generation failed")
    assert sessions.progress(key) == {}
    with sessions.writing(key) as page:
        assert not page.stop.is_set()
        assert sessions.progress(key) == {}


def test_expiry_preserves_active_projects(monkeypatch):
    sessions = Sessions()
    idle, running = uuid4(), uuid4()
    with sessions.writing(idle) as page:
        page.project = {"name": "idle"}
    with sessions.writing(running) as active:
        active.project = {"name": "running"}
        future = max(page.updated, active.updated) + 86401
        monkeypatch.setattr("app.sessions.time.monotonic", lambda: future)
        with sessions.writing(idle) as fresh:
            with pytest.raises(MissingProject):
                fresh.current()
        sessions.stop(running)
        assert active.stop.is_set()
    with sessions.writing(running) as resumed:
        assert resumed.current() == {"name": "running"}
