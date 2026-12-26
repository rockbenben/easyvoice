import codecs
import re

# ── 字幕配音：编码自适应解码 + 解析字幕 + 按时间轴拼接 ───────────────────
# 编码探测策略参考 web-tools-by-ai (src/app/utils/encoding.ts)：
#   1. 明确 BOM（UTF-8 / UTF-32 / UTF-16）直接按对应编码严格解码；
#   2. 扫前 4KB 的 NUL 密度——密集则不是 UTF-8 文本，能按奇偶位判出端序则按 UTF-16LE/BE 解，
#      判不出跳过 UTF-8 快路交给探测器（防止 NUL 合法通过 UTF-8 产出夹花垃圾）；
#   3. 非 NUL 密集先走 UTF-8 严格快路（允许偶发游离 NUL 并剥离）；
#   4. 非 UTF-8：从首个非 ASCII 字节起（带 1KB 前置上下文）取 512KB 样本交给 chardet 探测，
#      拒绝自相矛盾的 "ascii" 与低置信度猜测，升级超集编码后全文严格解码；判不出则明确抛 UnicodeError，
#      绝不静默回退 errors="replace" 吐满屏 U+FFFD。
_NUL_SCAN_BYTES = 4096
_NUL_DENSITY_DIVISOR = 4
_ENDIAN_PARITY_DOMINANCE = 8
_DETECT_SAMPLE_BYTES = 512 * 1024
_DETECT_CONTEXT_BEFORE = 1024
_MIN_DETECT_CONFIDENCE = 0.5
_NON_ASCII_RE = re.compile(rb"[\x80-\xff]")
_BAD_CTRL_RE = re.compile(r"[\x01-\x08\x0b\x0c\x0e-\x1f]")
_ENCODING_UPGRADES = {
    "gb2312": "gb18030",
    "gbk": "gb18030",
    "iso-8859-1": "cp1252",
    "latin-1": "cp1252",
    "latin1": "cp1252",
    "windows-1252": "cp1252",
    "euc-kr": "cp949",
    "shift_jis": "cp932",
    "shift-jis": "cp932",
    "sjis": "cp932",
}


def _detect_sample_encoding(sample: bytes) -> str | None:
    """用 chardet（缺失时回退 charset_normalizer）识别非 UTF-8 样本编码。"""
    try:
        import chardet
        res = chardet.detect(sample)
        enc = (res.get("encoding") or "").strip().lower()
        conf = float(res.get("confidence") or 0.0)
        # Repeated short GBK dialogue can look like low-confidence MacRoman.
        # Reject the ambiguous sample instead of silently losing role prefixes.
        if enc == "macroman" and conf < 0.7:
            return None
        if enc and enc != "ascii" and conf >= _MIN_DETECT_CONFIDENCE:
            return enc
        return None
    except ImportError:
        pass
    try:
        import charset_normalizer
        best = charset_normalizer.from_bytes(
            sample,
            cp_isolation=[
                "utf_16_le", "utf_16_be", "utf_32_le", "utf_32_be",
                "gb18030", "big5", "cp932", "euc_jp", "cp949",
                "cp1252", "cp1251", "cp1250", "cp1253", "cp1254",
                "cp1255", "cp1256", "cp1257", "cp1258", "cp874", "koi8_r",
            ],
        ).best()
        if best and best.encoding and best.encoding.lower() != "ascii":
            return best.encoding.lower()
    except ImportError:
        pass
    return None


def _looks_like_binary(text: str) -> bool:
    if "\x00" in text or "\ufffd" in text:
        return True
    sample = text[:4096]
    if not sample:
        return False
    return len(_BAD_CTRL_RE.findall(sample)) * 100 > len(sample)


def decode_subtitle_bytes(data: bytes) -> str:
    """自适应解码字幕字节流为 str；无法可靠识别时抛 UnicodeError，绝不静默返回乱码。"""
    if not data:
        return ""

    # 显式 BOM（UTF-32 必须在 UTF-16 之前判断，因 UTF-32-LE BOM 以 UTF-16-LE BOM 开头）
    if data.startswith(codecs.BOM_UTF8):
        text = data.decode("utf-8-sig").replace("\x00", "")
        if _looks_like_binary(text):
            raise UnicodeError("binary content after UTF-8 BOM")
        return text
    if data.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        text = data.decode("utf-32")
        if _looks_like_binary(text):
            raise UnicodeError("binary content after UTF-32 BOM")
        return text
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = data.decode("utf-16")
        if _looks_like_binary(text):
            raise UnicodeError("binary content after UTF-16 BOM")
        return text

    # 1. NUL 密度与无 BOM UTF-16 端序判定
    head = data[:_NUL_SCAN_BYTES]
    even_nuls = head[0::2].count(0)
    odd_nuls = head[1::2].count(0)
    nul_dense = (even_nuls + odd_nuls) * _NUL_DENSITY_DIVISOR >= len(head)

    if nul_dense:
        if odd_nuls > even_nuls * _ENDIAN_PARITY_DOMINANCE:
            text = data.decode("utf-16-le").lstrip("\ufeff")
            if not _looks_like_binary(text):
                return text
        elif even_nuls > odd_nuls * _ENDIAN_PARITY_DOMINANCE:
            text = data.decode("utf-16-be").lstrip("\ufeff")
            if not _looks_like_binary(text):
                return text
    else:
        # 2. 非 NUL 密集：UTF-8 严格快路（游离的单个 NUL 直接剥离，不误拒合法 UTF-8）
        try:
            text = data.decode("utf-8").replace("\x00", "")
            if not _looks_like_binary(text):
                return text
        except UnicodeDecodeError:
            pass
        # CJK 占比很高的无 BOM UTF-16：NUL 密度可能低于 25%，但 UTF-8 严格解码已失败且奇偶偏斜明显
        if (even_nuls + odd_nuls) >= 8 and len(data) % 2 == 0:
            for cond, enc in (
                (odd_nuls > even_nuls * _ENDIAN_PARITY_DOMINANCE, "utf-16-le"),
                (even_nuls > odd_nuls * _ENDIAN_PARITY_DOMINANCE, "utf-16-be"),
            ):
                if cond:
                    try:
                        text = data.decode(enc).lstrip("\ufeff")
                        if not _looks_like_binary(text):
                            return text
                    except UnicodeDecodeError:
                        pass

    # 3. 统计探测：非 NUL 密集从首个非 ASCII 字节起取样（避免前半段纯 ASCII 误判成 ascii）
    if nul_dense:
        sample_start = 0
    else:
        m = _NON_ASCII_RE.search(data)
        first_non_ascii = m.start() if m else 0
        sample_start = max(0, first_non_ascii - _DETECT_CONTEXT_BEFORE)
    sample = data[sample_start : sample_start + _DETECT_SAMPLE_BYTES]

    detected = _detect_sample_encoding(sample)
    if not detected:
        raise UnicodeError("unrecognized text encoding")

    target = _ENCODING_UPGRADES.get(detected, detected)
    candidates = [target]
    if target == "cp1252" and detected in ("iso-8859-1", "latin-1", "latin1"):
        candidates.append("iso-8859-1")

    for enc in candidates:
        try:
            text = data.decode(enc).lstrip("\ufeff")
        except (LookupError, UnicodeError):
            continue
        if not _looks_like_binary(text):
            return text
    raise UnicodeError(f"unsupported or corrupt encoding: {detected}")


def _parse_ts(s: str) -> float:
    """'HH:MM:SS,mmm' / 'MM:SS.mmm' / 'MM:SS' / 'SS.mmm' → 秒。"""
    s = s.strip().replace(",", ".")
    parts = s.split(":")
    if len(parts) == 3:
        h, m, sec = parts
    elif len(parts) == 2:
        h, m, sec = "0", parts[0], parts[1]
    elif len(parts) == 1 and parts[0]:
        h, m, sec = "0", "0", parts[0]
    else:
        return 0.0
    ms = "0"
    if "." in sec:
        sec, ms = sec.split(".", 1)
    return int(h) * 3600 + int(m) * 60 + int(sec) + int((ms + "000")[:3]) / 1000.0


_MAX_TIMELINE_SEC = 6 * 3600   # 时间轴上限(6h)：挡住异常/恶意时间戳(如 99:00:00)导致的超大内存分配
_LRC_TIME = re.compile(r"\s*\[(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\]")
# 匹配 SRT/VTT 标准时间行（允许省小时、1-3 位毫秒、省毫秒或纯秒变体、两侧空格/Tab 或无空格）
_SRT_TIME_LINE = re.compile(
    r"^\s*((?:\d+:)?\d{1,2}:\d{2}(?:[,.]\d{1,3})?|\d+(?:\.\d+)?)"
    r"[ \t]*-->[ \t]*"
    r"((?:\d+:)?\d{1,2}:\d{2}(?:[,.]\d{1,3})?|\d+(?:\.\d+)?)(?:\s.*)?$"
)
_VTT_META_HEAD = re.compile(r"^(?:NOTE|STYLE|REGION)(?:\s|$)")
_INLINE_STYLE_TAG = re.compile(r"</?(?:[ibus](?:\.[^\s>]+)?|font(?:\s[^>]*)?|c(?:\.[^\s>]+)?(?:\s[^>]*)?|v(?:\.[^\s.>]+)*(?:[ \t]+[^>]*)?)>", re.I)
_VTT_INLINE_TS = re.compile(r"<\d{1,2}:\d{2}(?::\d{2})?(?:\.\d{1,3})?>")
_ASS_OVERRIDE_TAG = re.compile(r"\{\\[^}]*\}")


def _clean_cue_text(text: str) -> str:
    """剥离 SRT/VTT/ASS 常见排版内联标签（<i>/<font>/<c>/<v>/<00:01.20>/{\\an8}），避免被朗读进音频。"""
    if "<" in text:
        text = _VTT_INLINE_TS.sub("", _INLINE_STYLE_TAG.sub("", text))
    if "{\\" in text:
        text = _ASS_OVERRIDE_TAG.sub("", text)
    return " ".join(text.split())


def parse_subtitles(content: str) -> list:
    """解析 SRT / VTT / LRC → [{'start':秒,'end':秒,'text':str}]，按开始时间排序。"""
    return parse_subtitles_ex(content)[0]


def parse_subtitles_ex(content: str):
    """同 parse_subtitles，但额外返回因超出时间轴上限(_MAX_TIMELINE_SEC)被丢弃的条数，
    供 UI 提示，避免超长字幕被静默截断。返回 (cues, dropped)。"""
    content = (content or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff").strip()
    cues = []
    raw_lines = content.split("\n") if content else []
    has_srt_time = any(_SRT_TIME_LINE.match(line) for line in raw_lines)
    if has_srt_time:                                       # SRT / VTT（含紧凑无空行、VTT NOTE/STYLE 块）
        in_meta = False
        cur_start = None
        cur_end = None
        cur_lines: list[str] = []
        last_seq = 0

        def _flush():
            nonlocal cur_start, cur_end, cur_lines
            if cur_start is not None and cur_end is not None and cur_end > cur_start:
                cleaned = _clean_cue_text(" ".join(cur_lines))
                if cleaned:
                    cues.append({"start": cur_start, "end": cur_end, "text": cleaned})
            cur_start = None
            cur_end = None
            cur_lines = []

        for idx, line in enumerate(raw_lines):
            trimmed = line.strip()
            m = _SRT_TIME_LINE.match(trimmed)
            if m:
                in_meta = False
                # 紧凑 SRT：如果紧挨本时间行上方的一行是纯数字序号（且被收进了上一条文本），先弹回
                if cur_lines and cur_lines[-1].isdigit() and (
                    int(cur_lines[-1]) == last_seq + 1 or (idx >= 2 and not raw_lines[idx - 2].strip())
                ):
                    last_seq = int(cur_lines.pop())
                elif idx >= 1 and raw_lines[idx - 1].strip().isdigit():
                    last_seq = int(raw_lines[idx - 1].strip())
                _flush()
                try:
                    cur_start = _parse_ts(m.group(1))
                    cur_end = _parse_ts(m.group(2))
                except Exception:
                    cur_start = cur_end = None
                continue

            if not trimmed:
                in_meta = False
                _flush()
                continue

            at_block_start = idx == 0 or not raw_lines[idx - 1].strip()
            if at_block_start and _VTT_META_HEAD.match(trimmed):
                _flush()
                in_meta = True
                continue
            if in_meta:
                continue
            if cur_start is None:
                continue
            # 下一行若是时间行，且当前行在空行后（VTT cue id 或 SRT 序号），不并入正文
            if idx + 1 < len(raw_lines) and _SRT_TIME_LINE.match(raw_lines[idx + 1].strip()):
                if trimmed.isdigit() and (at_block_start or int(trimmed) == last_seq + 1):
                    last_seq = int(trimmed)
                    continue
            cur_lines.append(trimmed)
        _flush()
    else:                                                  # LRC
        raw = []
        for line in raw_lines:
            pos, starts = 0, []
            while match := _LRC_TIME.match(line, pos):
                minutes, seconds, fraction = match.groups()
                millis = int((fraction or "0").ljust(3, "0"))
                starts.append(int(minutes) * 60 + int(seconds) + millis / 1000)
                pos = match.end()
            text = _clean_cue_text(line[pos:].strip())
            if text:
                raw.extend((start, text) for start in starts)
        raw.sort(key=lambda x: x[0])
        for i, (t, txt) in enumerate(raw):
            end = raw[i + 1][0] if i + 1 < len(raw) else t + 4.0
            if txt:
                cues.append({"start": t, "end": end, "text": txt})
    # 丢弃开始时间超出合理上限的字幕(异常/恶意时间戳)，否则时间轴缓冲会被撑到几十 GB
    kept = [c for c in cues if 0 <= c["start"] < _MAX_TIMELINE_SEC]
    dropped = len(cues) - len(kept)
    kept.sort(key=lambda c: c["start"])
    return kept, dropped
