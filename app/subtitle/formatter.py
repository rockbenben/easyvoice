def _fmt_srt_ts(sec: float) -> str:
    total_ms = int(round(max(0.0, float(sec)) * 1000))
    h = total_ms // 3600000
    m = (total_ms // 60000) % 60
    s = (total_ms // 1000) % 60
    ms = total_ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def cues_to_srt(cues) -> str:
    """[(start_sec, dur_sec, text)] → SRT 文本(反映实际生成时长，便于配视频时校准)。"""
    out = []
    for i, (start, dur, text) in enumerate(cues, 1):
        out.append(str(i))
        out.append(f"{_fmt_srt_ts(start)} --> {_fmt_srt_ts(start + dur)}")
        # 编辑框中的空行会被 SRT 读取器当成条目结束，保留换行但移除空行。
        out.append("\n".join(line for line in str(text).splitlines() if line.strip()).strip())
        out.append("")
    return "\n".join(out)
