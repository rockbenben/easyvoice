from pathlib import Path
import re
import threading

_WIN_RESERVED = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)
_ILLEGAL_NAME_RE = re.compile(r'[\x00-\x1f<>:"/\\|?*]+')
_EXCERPT_SEP_RE = re.compile(r"[^\w\s-]+")
_OUTPUT_NAME_LOCK = threading.Lock()


def source_stem(path_or_name: str) -> str:
    """从文件路径或文件名提取去扩展名的主干（兼容 Windows/POSIX 路径分隔符）。"""
    raw = (path_or_name or "").replace("\\", "/").strip()
    if not raw:
        return ""
    leaf = raw.rsplit("/", 1)[-1].strip()
    if not leaf or (leaf.startswith(".") and leaf.count(".") == 1):
        return ""
    return Path(leaf).stem


def safe_stem(name: str, *, fallback: str = "easyvoice", max_len: int = 48) -> str:
    """清洗为跨平台安全的文件名主干：保留中文与常规字符，剥离路径穿越、非法字符与 Windows 保留名。"""
    text = (name or "").replace("\\", "/").strip()
    if "/" in text:
        text = text.rsplit("/", 1)[-1]
    text = _ILLEGAL_NAME_RE.sub("_", text)
    text = re.sub(r"\s+", " ", text).strip(" ._")
    if max_len > 0 and len(text) > max_len:
        text = text[:max_len].rstrip(" ._")
    if not text or text.split(".", 1)[0].lower() in _WIN_RESERVED:
        return fallback
    return text


def tts_output_stem(text: str, voice_name: str = "") -> str:
    """朗读配音文件名主干：<音色名>_<正文前16字>；无音色名时取正文前20字；全标点/空文本兜底。"""
    clean_voice = safe_stem(voice_name, fallback="", max_len=16) if (voice_name or "").strip() else ""
    excerpt_limit = 16 if clean_voice else 20
    raw_excerpt = re.sub(r"\s+", " ", _EXCERPT_SEP_RE.sub(" ", text or "")).strip(" -_")
    clean_excerpt = safe_stem(raw_excerpt, fallback="", max_len=excerpt_limit) if raw_excerpt else ""
    if clean_voice and clean_excerpt:
        combined = f"{clean_voice}_{clean_excerpt}"
    else:
        combined = clean_voice or clean_excerpt
    return safe_stem(combined, fallback="easyvoice", max_len=48)


_KNOWN_MEDIA_EXTS = frozenset({
    ".srt", ".vtt", ".lrc", ".txt",
    ".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v",
    ".wav", ".mp3", ".flac", ".m4a", ".ogg",
})


def dub_output_stem(source_name: str, *, fallback: str = "subtitle_dub") -> str:
    """字幕配音/视频合成文件名主干：<源文件名>_dub（避免覆盖原字幕或原视频）。"""
    raw = (source_name or "").replace("\\", "/").strip()
    leaf = raw.rsplit("/", 1)[-1].strip() if raw else ""
    if leaf and Path(leaf).suffix.lower() in _KNOWN_MEDIA_EXTS:
        leaf = Path(leaf).stem
    base = safe_stem(leaf, fallback="", max_len=44)
    if not base:
        return fallback
    if base.lower().endswith("_dub"):
        return safe_stem(base, fallback=fallback, max_len=48)
    return safe_stem(f"{base}_dub", fallback=fallback, max_len=48)


def unique_output_paths(directory: Path, stem: str, exts: tuple[str, ...]) -> list[Path]:
    """在 directory 内分配不重名的一组同主干路径（支持单文件或 wav+srt 成对查重）。

    采用大小写不敏感去重，重名依次递增 ` (2)`、` (3)`，并在锁内原子占位避免并发撞车。
    """
    directory.mkdir(parents=True, exist_ok=True)
    base = safe_stem(stem, fallback="easyvoice", max_len=48)
    norm_exts = tuple(e if e.startswith(".") else f".{e}" for e in exts)
    with _OUTPUT_NAME_LOCK:
        existing = {p.name.lower() for p in directory.iterdir()}
        seq = 1
        while True:
            cand_stem = base if seq == 1 else f"{base} ({seq})"
            paths = [directory / f"{cand_stem}{ext}" for ext in norm_exts]
            if not any(p.name.lower() in existing or p.exists() for p in paths):
                reserved = []
                try:
                    for p in paths:
                        with open(p, "xb"):
                            pass
                        reserved.append(p)
                    return paths
                except FileExistsError:
                    for p in reserved:
                        try:
                            p.unlink(missing_ok=True)
                        except OSError:
                            pass
                    existing = {p.name.lower() for p in directory.iterdir()}
            seq += 1
