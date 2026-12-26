import json
import subprocess
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest


@pytest.fixture
def frontend(tmp_path, monkeypatch):
    import app_main
    (tmp_path / "index.html").touch()
    monkeypatch.setattr(app_main.api, "DIST", tmp_path)


def test_main_builds_and_launches(monkeypatch, frontend):
    import os
    import app_main
    calls = {}
    def serve(sock, open_browser):
        calls["addr"] = sock.getsockname()
        calls["browser"] = open_browser
    monkeypatch.setattr(app_main, "_serve", serve)
    monkeypatch.setattr(app_main, "_candidate_ports", lambda: (0,))
    monkeypatch.delenv("EASYVOICE_PORT", raising=False)
    monkeypatch.setattr(app_main, "_acquire_instance_lock", lambda *a, **kw: 1)
    # 避免测试对真实 voices/presets 目录产生 seed 副作用
    monkeypatch.setattr(app_main.seed, "seed_defaults", lambda: calls.setdefault("seeded", True))
    monkeypatch.setattr(app_main.tts_engine, "warmup", lambda: None)  # 别在测试里真加载模型
    monkeypatch.setattr(app_main.tts_engine, "ensure_model", lambda mid: None)
    monkeypatch.setattr(app_main.tts_engine, "add_bundled_ffmpeg_to_path", lambda: None)
    monkeypatch.setattr(app_main.config, "ensure_dirs", lambda: None)
    app_main.main(open_browser=True)
    assert calls.get("seeded") is True
    assert calls["browser"]
    assert calls["addr"][0] == "127.0.0.1"
    assert calls["addr"][1] > 0
    assert os.environ.get("MODELSCOPE_CACHE")

def test_main_ensures_model_before_launch(monkeypatch, frontend):
    import app_main
    order = []
    monkeypatch.setattr(app_main, "_serve", lambda *a: order.append("launch"))
    monkeypatch.setattr(app_main, "_candidate_ports", lambda: (0,))
    monkeypatch.setattr(app_main.seed, "seed_defaults", lambda: None)
    monkeypatch.setattr(app_main.tts_engine, "warmup", lambda: None)
    monkeypatch.setattr(app_main.config, "ensure_dirs", lambda: None)
    monkeypatch.setattr(app_main.tts_engine, "add_bundled_ffmpeg_to_path",
                        lambda: order.append("ffmpeg"))
    monkeypatch.setattr(app_main.tts_engine, "ensure_model",
                        lambda mid: order.append("ensure_model"))
    app_main.main(open_browser=False)
    assert order == ["ffmpeg", "ensure_model", "launch"]   # 先配 ffmpeg、再下模型、最后起界面


def test_candidate_ports_honors_env_override(monkeypatch):
    import app_main
    monkeypatch.delenv("EASYVOICE_PORT", raising=False)
    assert app_main._candidate_ports() == (7860, 7861, 8600, 9000, 5000)

    monkeypatch.setenv("EASYVOICE_PORT", "8123")
    assert app_main._candidate_ports() == (8123, 7860, 7861, 8600, 9000, 5000)

    monkeypatch.setenv("EASYVOICE_PORT", "8600")
    assert app_main._candidate_ports() == (8600, 7860, 7861, 9000, 5000)

    monkeypatch.setenv("EASYVOICE_PORT", "not-a-port")
    assert app_main._candidate_ports() == (7860, 7861, 8600, 9000, 5000)


def test_second_launch_opens_existing_instance_without_loading_model(monkeypatch):
    import app_main
    opened = []
    monkeypatch.setattr(app_main, "_acquire_instance_lock", lambda *a, **kw: None)
    monkeypatch.setattr(app_main, "_wait_for_running_instance", lambda *a, **kw: "http://127.0.0.1:7861")
    monkeypatch.setattr(app_main.webbrowser, "open", lambda url: opened.append(url))
    monkeypatch.setattr(app_main.tts_engine, "ensure_model",
                        lambda *a, **kw: pytest.fail("second instance must not download/load model"))
    monkeypatch.setattr(app_main.api, "create_app",
                        lambda *a, **kw: pytest.fail("second instance must not build UI"))

    app_main.main(open_browser=True)
    assert opened == ["http://127.0.0.1:7861"]


def _serve_config(payload: dict):
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_running_instance_url_detects_easyvoice_and_ignores_other_apps():
    import app_main

    ev_srv, ev_t = _serve_config({"title": "EasyVoice", "version": "6.0"})
    other_srv, other_t = _serve_config({"title": "OtherApp"})
    try:
        ev_port = ev_srv.server_address[1]
        other_port = other_srv.server_address[1]
        assert app_main._running_instance_url((other_port,)) is None
        assert app_main._running_instance_url((other_port, ev_port)) == f"http://127.0.0.1:{ev_port}"
    finally:
        for srv, t in ((ev_srv, ev_t), (other_srv, other_t)):
            srv.shutdown()
            srv.server_close()
            t.join(timeout=2)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows named mutex")
def test_instance_lock_is_atomic_across_processes():
    root = Path(__file__).resolve().parents[1]
    name = f"Local\\easyvoice-test-{uuid.uuid4().hex}"
    holder_code = (
        "import sys, time\n"
        "from app_main import _acquire_instance_lock, _release_instance_lock\n"
        "h = _acquire_instance_lock(sys.argv[1])\n"
        "print('acquired' if h is not None else 'busy', flush=True)\n"
        "time.sleep(5)\n"
        "_release_instance_lock(h)\n"
    )
    check_code = (
        "import sys\n"
        "from app_main import _acquire_instance_lock, _release_instance_lock\n"
        "h = _acquire_instance_lock(sys.argv[1])\n"
        "print('busy' if h is None else 'acquired', flush=True)\n"
        "_release_instance_lock(h)\n"
    )
    holder = subprocess.Popen(
        [sys.executable, "-c", holder_code, name],
        cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "acquired"
        res = subprocess.run(
            [sys.executable, "-c", check_code, name],
            cwd=root, capture_output=True, text=True, timeout=10,
        )
        assert res.returncode == 0
        assert res.stdout.strip() == "busy"
    finally:
        holder.terminate()
        holder.wait(timeout=5)
        if holder.stdout is not None:
            holder.stdout.close()
