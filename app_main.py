import ctypes
import http.client
import json
import os
import logging
import sys
import time
import socket
import uvicorn
import threading
import traceback as _traceback
import webbrowser
from app import api, config, seed, tts_engine

_INSTANCE_MUTEX_NAME = r"Local\easyvoice-instance"
_DEFAULT_PORTS = (7860, 7861, 8600, 9000, 5000)


class _QuietClientCancelNoise(logging.Filter):
    """吞掉浏览器取消媒体请求(音频试听拉取够了就主动断开)引发的无害报错噪音：
    h11 'Too little data for declared Content-Length' + WinError 10054 连接重置。
    这类报错并非服务端故障——文件其实正常外发，只是客户端中途取消。"""
    _N = ("Too little data for declared Content-Length", "WinError 10054",
          "ConnectionResetError", "_call_connection_lost")

    def filter(self, record):
        try:
            blob = record.getMessage()
            if record.exc_info:
                blob += "".join(_traceback.format_exception(*record.exc_info))
        except Exception:
            return True
        return not any(n in blob for n in self._N)


def _candidate_ports() -> tuple[int, ...]:
    """候选监听端口：优先使用环境变量 EASYVOICE_PORT，再按默认顺序回退。"""
    raw = os.environ.get("EASYVOICE_PORT", "").strip()
    if raw:
        try:
            port = int(raw)
        except ValueError:
            port = 0
        if 1 <= port <= 65535:
            return (port, *(p for p in _DEFAULT_PORTS if p != port))
    return _DEFAULT_PORTS


def _acquire_instance_lock(name: str = _INSTANCE_MUTEX_NAME) -> int | None:
    """Windows 命名互斥锁：只有拿到锁的进程可以启动服务，避免重复双击多开吃光显存/内存。"""
    if sys.platform != "win32":
        return 1
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel32.CreateMutexW
    create.restype = ctypes.c_void_p
    create.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    close = kernel32.CloseHandle
    close.argtypes = [ctypes.c_void_p]
    close.restype = ctypes.c_bool
    handle = create(None, False, name)
    if not handle:
        return 1
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        close(ctypes.c_void_p(handle))
        return None
    return int(handle)


def _release_instance_lock(handle: int | None) -> None:
    if sys.platform != "win32" or not handle or handle == 1:
        return
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        close = kernel32.CloseHandle
        close.argtypes = [ctypes.c_void_p]
        close.restype = ctypes.c_bool
        close(ctypes.c_void_p(handle))
    except Exception:
        pass


def _running_instance_url(ports: tuple[int, ...] | None = None, *, timeout: float = 0.5) -> str | None:
    """探测候选端口上是否已有 EasyVoice 实例在运行（通过 /config 的 title 识别）。"""
    for port in (ports if ports is not None else _candidate_ports()):
        if not (1 <= port <= 65535):
            continue
        conn = None
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
            conn.request("GET", "/config")
            resp = conn.getresponse()
            if resp.status != 200:
                continue
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            if isinstance(data, dict) and data.get("title") == "EasyVoice":
                return f"http://127.0.0.1:{port}"
        except (OSError, http.client.HTTPException, ValueError, TypeError):
            continue
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    return None


def _wait_for_running_instance(ports: tuple[int, ...] | None = None, *, timeout: float = 6.0) -> str | None:
    deadline = time.monotonic() + timeout
    while True:
        url = _running_instance_url(ports)
        if url:
            return url
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.25)


def _serve(sock, open_browser):
    app = api.create_app(lambda: setattr(server, "should_exit", True))
    server = uvicorn.Server(uvicorn.Config(app, access_log=False))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    print(f"EasyVoice {url}", flush=True)

    def open_when_ready():
        while not server.started and not server.should_exit:
            time.sleep(0.1)
        if server.started:
            webbrowser.open(url)

    if open_browser:
        threading.Thread(target=open_when_ready, daemon=True).start()
    server.run(sockets=[sock])


def main(open_browser: bool = True, *, single_instance: bool = True) -> None:
    lock_handle = _acquire_instance_lock() if single_instance else 1
    if lock_handle is None:
        url = _wait_for_running_instance()
        if url:
            print(f"EasyVoice 已在运行，正在打开已有页面：{url}\n"
                  f"EasyVoice is already running; opening {url}", flush=True)
            if open_browser:
                webbrowser.open(url)
            return
        print("EasyVoice 正在启动中，请稍候片刻再试。\n"
              "EasyVoice is already starting; please wait a moment.", flush=True)
        return

    try:
        # 吞掉浏览器取消音频拉取导致的无害 ASGI/连接重置噪音(不影响功能，仅清控制台)
        _qf = _QuietClientCancelNoise()
        for _ln in ("uvicorn.error", "uvicorn", "asyncio"):
            logging.getLogger(_ln).addFilter(_qf)
        # 清掉无害但吓人的控制台噪音：SoX 探测告警(我们用 ffmpeg，不需要 sox)。
        # sox/log.py 在 import 时会把自己的 logger 级别重置回 WARNING，故不能靠 setLevel；
        # 改为阻断其传播到 root 并挂 NullHandler——sox 不碰这两项，能稳定吞掉那段告警块。
        _sox_log = logging.getLogger("sox")
        _sox_log.addHandler(logging.NullHandler())
        _sox_log.propagate = False
        if not (api.DIST / "index.html").is_file():
            raise RuntimeError("Build the UI first: cd frontend && npm ci && npm run build")
        config.ensure_dirs()
        tts_engine.add_bundled_ffmpeg_to_path()
        os.environ.setdefault("MODELSCOPE_CACHE", str(config.MODELS_DIR))
        tts_engine.ensure_model(config.MODEL_06B)   # 缺模型则先下载(带进度)，下完再起界面
        seed.seed_defaults()
        threading.Thread(target=tts_engine.warmup, daemon=True).start()
        for port in _candidate_ports():
            with socket.socket() as sock:
                try:
                    sock.bind(("127.0.0.1", port))
                except OSError:
                    print(f"Port {port} unavailable, trying next…", flush=True)
                    continue
                _serve(sock, open_browser)
                return
        raise RuntimeError("没有可用端口 / No candidate port available")
    finally:
        _release_instance_lock(lock_handle)

if __name__ == "__main__":
    main()
