"""Audio conversion, silence trimming and subtitle timeline assembly."""
import os
import shutil
import subprocess

import numpy as np
import soundfile as sf

from app import config
from app.output_files import dub_output_stem, unique_output_paths
from app.subtitle.formatter import cues_to_srt


def convert_reference(src, dst):
    subprocess.run([_ffmpeg_exe(), "-nostdin", "-v", "error",
                    "-protocol_whitelist", "file,pipe", "-i", src, "-vn",
                    "-ac", "1", "-ar", "24000", dst],
                   check=True, timeout=90, capture_output=True)


def _ffmpeg_exe() -> str:
    """定位 ffmpeg：优先用随整合包附带的副本，其次系统 PATH。
    都没有时返回 'ffmpeg'，由 _apply_speed 的异常兜底优雅降级。"""
    for c in (config.ROOT / "ffmpeg" / "ffmpeg.exe",
              config.ROOT / "runtime" / "Library" / "bin" / "ffmpeg.exe"):
        if c.exists():
            return str(c)
    return shutil.which("ffmpeg") or "ffmpeg"


def add_bundled_ffmpeg_to_path() -> None:
    """将随包 ffmpeg 目录放入 PATH，供音频依赖调用。"""
    import os
    exe = _ffmpeg_exe()
    if not os.path.isabs(exe) or not os.path.exists(exe):
        return
    d = os.path.dirname(exe)
    if d not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


def _apply_speed(wav_path: str, speed: float) -> str:
    """Post-process WAV with ffmpeg atempo to change speed (pitch-preserving).

    speed is clamped to [0.5, 2.0]. Transforms via a sibling temp file and replaces
    wav_path in place so outputs/ does not accumulate un-sped copies or _spd suffixes.
    On any error (ffmpeg missing, non-zero exit) cleans up the temp file and returns
    original path unchanged.
    """
    speed = max(0.5, min(2.0, speed))
    base, ext = os.path.splitext(wav_path)
    tmp_path = f"{base}.spd.tmp{ext}"
    try:
        result = subprocess.run(
            [_ffmpeg_exe(), "-y", "-i", wav_path,
             "-filter:a", f"atempo={speed}", tmp_path],
            capture_output=True, timeout=60
        )
        if result.returncode != 0 or not os.path.exists(tmp_path):
            return wav_path
        os.replace(tmp_path, wav_path)
        return wav_path
    except Exception:
        return wav_path
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _trim_silence(audio, sr, thresh=0.01, pad_ms=80):
    """去掉首尾异常长的静音(qwen-tts 偶发)；保留 pad_ms 余量，避免切到气口/弱音。"""
    if audio is None or audio.size == 0:
        return audio
    idx = np.nonzero(np.abs(audio) > thresh)[0]
    if idx.size == 0:
        return audio[:int(sr * 0.1)]            # 整段都是静音 → 留 0.1s 占位
    pad = int(sr * pad_ms / 1000)
    return audio[max(0, idx[0] - pad): min(audio.size, idx[-1] + 1 + pad)]


def _atempo_np(audio, sr, ratio):
    """对 numpy 音频做保音高变速(ffmpeg atempo)；失败则原样返回。"""
    ratio = max(0.5, min(2.0, float(ratio)))
    if abs(ratio - 1.0) < 0.02:
        return audio
    import os
    import tempfile
    d = tempfile.mkdtemp()
    tin, tout = os.path.join(d, "i.wav"), os.path.join(d, "o.wav")
    try:
        sf.write(tin, audio, sr)
        r = subprocess.run([_ffmpeg_exe(), "-y", "-i", tin, "-filter:a", f"atempo={ratio}", tout],
                           capture_output=True, timeout=60)
        if r.returncode == 0 and os.path.exists(tout):
            a, _ = sf.read(tout, dtype="float32")
            return np.asarray(a, dtype=np.float32)
        return audio
    except Exception:
        return audio
    finally:
        for f in (tin, tout):
            try:
                os.remove(f)
            except Exception:
                pass
        try:
            os.rmdir(d)
        except Exception:
            pass


def assemble_timeline(items, max_speedup=1.5, sr=24000, source_name=""):
    """把若干已生成(已 trim)的单条音频按 start 放到时间轴；超时长则限速压缩贴轴；
    导出反映实际时长的对齐 SRT。items: [{'start','end','text','audio'}]。返回 (wav, srt)。"""
    placed, new_cues = [], []
    for c in items:
        audio = np.asarray(c["audio"], dtype=np.float32)
        slot = max(0.0, float(c["end"]) - float(c["start"]))
        dur = len(audio) / sr
        if slot > 0 and dur > slot:                    # 超时→保音高限速压缩
            audio = _atempo_np(audio, sr, min(max_speedup, dur / slot))
        placed.append((max(0, int(float(c["start"]) * sr)), audio))
        new_cues.append((float(c["start"]), len(audio) / sr, c["text"]))
    total = max((s + len(a) for s, a in placed), default=sr // 10)
    buf = np.zeros(total, dtype=np.float32)
    for s, a in placed:                                # 重叠则后者覆盖
        buf[s:s + len(a)] = a
    stem = dub_output_stem(source_name, fallback="subtitle_dub")
    wav_file, srt_file = unique_output_paths(config.OUTPUTS_DIR, stem, (".wav", ".srt"))
    wav_path, srt_path = str(wav_file), str(srt_file)
    try:
        sf.write(wav_path, buf, sr)
        with open(srt_path, "w", encoding="utf-8") as f:
            f.write(cues_to_srt(new_cues))
    except Exception:
        wav_file.unlink(missing_ok=True)
        srt_file.unlink(missing_ok=True)
        raise
    return wav_path, srt_path
