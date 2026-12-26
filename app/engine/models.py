"""Locate or download model weights without loading the inference stack."""
import os
from pathlib import Path

from app import config

_DOWNLOADED_DIRS = {}


def resolve_model_dir(model_id: str) -> str:
    """查找随包权重、旧版和新版 ModelScope 缓存，保留 SDK 返回的实际路径。"""
    if model_id in _DOWNLOADED_DIRS:
        local = Path(_DOWNLOADED_DIRS[model_id])
        if _has_model_files(local):
            return str(local)

    owner, _, name = model_id.rpartition("/")
    cache = Path(os.environ.get("MODELSCOPE_CACHE") or config.MODELS_DIR).expanduser()
    bundled = config.MODELS_DIR
    for root in (bundled, cache / "models", cache, bundled / "models"):
        for leaf in (name.replace(".", "___"), name):
            local = root / owner / leaf
            if _has_model_files(local):
                return str(local)

    # ModelScope may leave only a snapshot, since the legacy link is best-effort on Windows.
    for root in (cache / "models", cache):
        snapshots = root / "models" / model_id.replace("/", "--") / "snapshots"
        if not snapshots.is_dir():
            continue
        try:
            from modelscope.hub.cache_manager import resolve_cached_snapshot
            from modelscope_hub.errors import CacheError
        except ImportError:
            break
        try:
            local = resolve_cached_snapshot(model_id, cache_dir=root)
        except (CacheError, OSError):
            continue
        if _has_model_files(local):
            return str(local)
    return model_id


def _has_model_files(path: Path) -> bool:
    # ModelScope creates the destination before all weights have been downloaded.
    try:
        for name in ("config.json", "model.safetensors", "speech_tokenizer/model.safetensors"):
            file = path / name
            if not file.is_file() or not file.stat().st_size:
                return False
        return True
    except OSError:
        return False


def ensure_model(model_id: str) -> str:
    """确保模型权重在本地；缺失则从 ModelScope 下载(进度走控制台)。返回本地目录。
    幂等：已存在直接返回、不下载。下载失败抛带中英提示的 RuntimeError。"""
    local = resolve_model_dir(model_id)
    if local != model_id:                      # 已在本地
        return local
    print("首次启动需下载模型（仅首次，请稍候…）\n"
          "First launch: downloading the model (one-time), please wait…", flush=True)
    try:
        from modelscope import snapshot_download
        cache = Path(os.environ.get("MODELSCOPE_CACHE") or config.MODELS_DIR).expanduser()
        # ModelScope download workers share an unsynchronized .msc index on Windows.
        path = snapshot_download(model_id, cache_dir=str(cache / "models"),
                                 max_workers=1 if os.name == "nt" else 8)
        if not _has_model_files(Path(path)):
            raise RuntimeError("Incomplete model download")
    except Exception as e:
        raise RuntimeError(
            "模型下载失败，请检查网络后重试。 "
            "Model download failed; check your network and retry. "
            f"(detail: {e})") from e
    print("模型已就绪。Model ready.", flush=True)
    _DOWNLOADED_DIRS[model_id] = path
    return path


def has_17b_downloaded() -> bool:
    return resolve_model_dir(config.MODEL_17B) != config.MODEL_17B
