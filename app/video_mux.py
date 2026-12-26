# app/video_mux.py
import subprocess
from app import config, output_files
from app.engine import audio


def build_mux_cmd(video_path, audio_path, out_path,
                  keep_original=False, original_volume=0.15):
    """构造 ffmpeg 命令：替换原声(默认) 或 保留原声压低后与配音混合。"""
    ff = audio._ffmpeg_exe()
    if keep_original:
        return [ff, "-y", "-i", video_path, "-i", audio_path,
                "-filter_complex",
                f"[0:a:0]volume={original_volume}[a0];"
                "[a0][1:a:0]amix=inputs=2:duration=longest,apad[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-shortest", out_path]
    # 配音常短于视频(最后一句字幕多在片尾前结束)。apad 用静音把配音补到无限长，
    # 再由 -shortest 收到视频长度 → 输出恒等于视频时长：短则补静音到片尾(不截画面)，
    # 长则仍按视频截。缺 apad 时 -shortest 会把视频截到配音长度、丢尾部画面。
    return [ff, "-y", "-i", video_path, "-i", audio_path,
            "-map", "0:v", "-map", "1:a", "-c:v", "copy",
            "-af", "apad", "-shortest", out_path]


def mux(video_path, audio_path, keep_original=False, original_volume=0.15, source_name=""):
    """把配音合进视频，输出 mp4。ffmpeg 缺失/失败/输出目录不可写 → 返回 None（调用方降级为只给 wav+srt）。"""
    out_file = None
    try:
        preferred = output_files.source_stem(video_path) or output_files.source_stem(source_name)
        stem = output_files.dub_output_stem(preferred, fallback="dub")
        out_file = output_files.unique_output_paths(config.OUTPUTS_DIR, stem, (".mp4",))[0]
        out_path = str(out_file)
        cmd = build_mux_cmd(video_path, audio_path, out_path, keep_original, original_volume)
        r = subprocess.run(cmd, capture_output=True, timeout=1800)
        # 若原视频不含音轨，ffmpeg 会报滤镜绑定错误（matches no streams）。
        # 此处直接捕获并自动降级为替换原声模式，无需在每次导出前额外拉起 ffprobe 进程探测。
        if (keep_original and r.returncode != 0 and any(
            b"[0:a:0]volume=" in line and b"matches no streams" in line
            for line in r.stderr.splitlines()
        )):
            cmd = build_mux_cmd(video_path, audio_path, out_path)
            r = subprocess.run(cmd, capture_output=True, timeout=1800)
        if r.returncode == 0:
            return out_path
    except Exception:
        pass
    if out_file is not None:
        try:
            out_file.unlink(missing_ok=True)
        except OSError:
            pass
    return None
