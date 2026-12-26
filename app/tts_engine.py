"""Text and cue synthesis entry points. Public helpers remain importable here."""
import re

import numpy as np
import soundfile as sf
from opencc import OpenCC

from app import config
from app.engine import audio as processing, inference
from app.engine.audio import add_bundled_ffmpeg_to_path, assemble_timeline
from app.engine.inference import is_gpu, resolve_model_pref, warmup
from app.engine.models import ensure_model, has_17b_downloaded, resolve_model_dir
from app.output_files import dub_output_stem, safe_stem, source_stem, tts_output_stem, unique_output_paths
from app.subtitle.formatter import cues_to_srt
from app.subtitle.parser import decode_subtitle_bytes, parse_subtitles, parse_subtitles_ex

__all__ = [
    "add_bundled_ffmpeg_to_path", "assemble_timeline", "is_gpu", "resolve_model_pref", "warmup",
    "ensure_model", "has_17b_downloaded", "resolve_model_dir", "dub_output_stem", "safe_stem",
    "source_stem", "tts_output_stem", "unique_output_paths", "cues_to_srt", "decode_subtitle_bytes",
    "parse_subtitles", "parse_subtitles_ex", "normalize_text", "synthesize", "synthesize_one",
]

_T2S = OpenCC("t2s")


def normalize_text(text: str, lang: str) -> str:
    if lang == "chinese":
        return _T2S.convert(text)
    return text


_SPLIT_THRESHOLD = 200   # 超过此字符数则自动分段生成，避免单次超长截断/劣化


def _split_text(text: str, max_chars: int = _SPLIT_THRESHOLD) -> list:
    """按句末标点切句、贪心打包成 ≤max_chars 的小段；超长句再按逗号、最后按字数硬切。"""
    text = (text or "").strip()
    if not text:
        return []
    sents = [s for s in re.split(r'(?<=[。！？!?；;\n])', text) if s.strip()]
    pieces = []
    for s in sents:
        if len(s) <= max_chars:
            pieces.append(s)
            continue
        buf = ""                                       # 超长句：先按逗号切
        for x in re.split(r'(?<=[，,、])', s):
            if len(x) > max_chars:                     # 仍超长 → 按字数硬切
                if buf:
                    pieces.append(buf); buf = ""
                for i in range(0, len(x), max_chars):
                    pieces.append(x[i:i + max_chars])
            elif buf and len(buf) + len(x) > max_chars:
                pieces.append(buf); buf = x
            else:
                buf += x
        if buf:
            pieces.append(buf)
    chunks, cur = [], ""                                # 把碎句贪心拼回 ≤max_chars 的块
    for p in pieces:
        if cur and len(cur) + len(p) > max_chars:
            chunks.append(cur); cur = p
        else:
            cur += p
    if cur.strip():
        chunks.append(cur)
    return chunks or [text]


def synthesize(text, lang, ref_audio_path,
               temperature=0.9, top_p=0.9, speed=1.0,
               top_k=50, repetition_penalty=1.0, max_new_tokens=2048,
               ref_text=None, seed=0, model="auto", progress_cb=None,
               voice_name="") -> str:
    raw_text = text
    text = normalize_text(text, lang)
    device, source, rng = inference._prep_generation(model, seed)
    chunks = _split_text(text) if len(text) > _SPLIT_THRESHOLD else [text]
    if not chunks:                       # 全空白/纯标点超长 → 退回单段，避免 concatenate([]) 崩溃
        chunks = [text]
    total_chars = sum(len(c) for c in chunks) or 1
    done_chars, segs, sr = 0, [], 24000
    if progress_cb:
        progress_cb(0, total_chars)                     # 进度：先报总字数
    for ch in chunks:                                   # 逐段用同一音色生成
        wavs, sr = inference._raw_synthesize(ch, lang, ref_audio_path, device, source,
                                   temperature=temperature, top_p=top_p, top_k=top_k,
                                   repetition_penalty=repetition_penalty,
                                   max_new_tokens=max_new_tokens, ref_text=ref_text, rng=rng)
        segs.append(processing._trim_silence(np.asarray(wavs[0], dtype=np.float32), sr))   # 去首尾异常静音
        done_chars += len(ch)
        if progress_cb:
            progress_cb(done_chars, total_chars)
    if len(segs) == 1:
        audio = segs[0]
    else:                                               # 多段拼接，段间留 0.25s 停顿
        gap = np.zeros(int(sr * 0.25), dtype=np.float32)
        joined = []
        for i, w in enumerate(segs):
            if i:
                joined.append(gap)
            joined.append(w)
        audio = np.concatenate(joined)
    stem = tts_output_stem(raw_text, voice_name=voice_name)
    out = unique_output_paths(config.OUTPUTS_DIR, stem, (".wav",))[0]
    try:
        sf.write(str(out), audio, sr)
    except Exception:
        out.unlink(missing_ok=True)
        raise
    wav_path = str(out)
    if speed != 1.0:
        wav_path = processing._apply_speed(wav_path, speed)
    return wav_path

def _cue_token_cap(text: str, user_max: int) -> int:
    """按文本长度给单条字幕的 max_new_tokens 封顶，防止某条没收到 EOS 而跑飞出几十秒杂音。
    中文约 2.8 token/字，这里给 ~1.8 倍余量(不会截断正常语音，又能挡住跑飞)。"""
    return min(int(user_max), max(80, len(text or "") * 5))


def synthesize_one(text, lang, ref_audio_path, params=None):
    """单条合成原语：归一文本→按文本长度封顶 token→生成→去首尾异常静音。
    「生成全部」与「单条重录」共用此函数，保证行为一致。返回 (audio, sr)。"""
    params = params or {}
    text = normalize_text(text, lang)
    device, source, rng = inference._prep_generation(params.get("model", "auto"), params.get("seed", 0))
    cap = _cue_token_cap(text, int(params.get("max_new_tokens", 2048)))
    wavs, sr = inference._raw_synthesize(              # 复用统一推理包装(内含 _INFER_LOCK 与克隆模式 kwargs)
        text, lang, ref_audio_path, device, source,
        temperature=params.get("temperature", 0.9), top_p=params.get("top_p", 0.9),
        top_k=params.get("top_k", 50),
        repetition_penalty=params.get("repetition_penalty", 1.0),
        max_new_tokens=cap, rng=rng)
    return processing._trim_silence(np.asarray(wavs[0], dtype=np.float32), sr), sr
