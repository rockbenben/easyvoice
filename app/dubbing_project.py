# app/dubbing_project.py
import logging
import re
import uuid
from app import tts_engine
from app.subtitle import parser
import soundfile as sf
from app import config, voice_library

# 行首「名字：」/「Name:」前缀 → 角色。名字须是单个词(不含空白/冒号)、≤20 字、且非纯数字，
# 避免把普通字幕里的冒号误判为说话人：多词短语("Meeting at 12")因含空格不匹配、
# 时间("12:30")因名字是纯数字被排除，正文不再被吞掉。
SPEAKER_RE = re.compile(r"^\s*([^\s:：]{1,20})[:：](?!//)\s*(.+)$")
# funasr-subtitle 的说话人可改名为带空格的名字。右括号后必须有分隔空白和正文。
_BRACKET_SPEAKER = re.compile(r"^\s*\[([^\[\]\r\n]{1,32})\]\s+(\S.*)$")
_SOUND_LABELS = {"music", "applause", "laughter", "laughs", "silence", "inaudible",
                 "音乐", "音樂", "背景音乐", "背景音樂", "掌声", "掌聲", "笑声", "笑聲"}
DEFAULT_SPEAKER = "默认"
_LOG = logging.getLogger(__name__)


def split_speaker(text):
    """提取行首说话人前缀。命中返回 (角色, 去前缀文本)；否则 (None, 原文)。
    纯数字前缀(如时间 12:30)不算说话人，避免吞掉正文。"""
    bracket = _BRACKET_SPEAKER.match(text or "")
    if bracket:
        name = bracket.group(1).strip()
        if name and name.casefold() not in _SOUND_LABELS:
            return name, bracket.group(2).strip()
        return None, text.strip()
    m = SPEAKER_RE.match(text or "")
    if m and not m.group(1).isdigit():
        return m.group(1).strip(), m.group(2).strip()
    return None, (text or "").strip()


def build_project(content, lang, default_voice_id, detect_speakers=True, source_name=""):
    """解析字幕→识别说话人→建可编辑工程态。每个角色默认指向 default_voice_id。
    detect_speakers=False：不拆前缀，所有行归到单一「默认」角色——适合无说话人、
    但正文含冒号（时间/Note:/URL 等）的普通字幕，避免误拆吞字。"""
    cues_raw, dropped = parser.parse_subtitles_ex(content)
    cues, speakers = [], {}
    for i, c in enumerate(cues_raw):
        if detect_speakers:
            spk, clean = split_speaker(c["text"])
        else:
            spk, clean = None, (c["text"] or "").strip()
        spk = spk or DEFAULT_SPEAKER
        speakers.setdefault(spk, default_voice_id)
        cues.append({"idx": i, "start": c["start"], "end": c["end"],
                     "speaker": spk, "text": clean,
                     "audio_path": None, "status": "pending"})
    return {"id": uuid.uuid4().hex[:8], "lang": lang, "source_name": source_name or "",
            "speakers": speakers, "cues": cues, "dropped": dropped, "params": {}}


def _cue(project, idx):
    for c in project["cues"]:
        if c["idx"] == idx:
            return c
    raise KeyError(idx)


def set_speaker_voice(project, speaker, voice_id):
    """改某角色音色 → 该角色所有 cue 标脏(需重生)。"""
    project["speakers"][speaker] = voice_id
    for c in project["cues"]:
        if c["speaker"] == speaker:
            c["status"] = "dirty"
    return project


def set_cue_text(project, idx, text):
    """改单条文本 → 仅该条标脏。"""
    c = _cue(project, idx)
    text = (text or "").strip()
    if c["text"] != text:
        c["text"] = text
        c["status"] = "dirty"
    return project


def set_cue_speaker(project, idx, speaker):
    """改单条角色（缺则登记为未指派音色 None）→ 该条标脏。"""
    speaker = (speaker or "").strip() or DEFAULT_SPEAKER
    c = _cue(project, idx)
    if c["speaker"] != speaker:
        project["speakers"].setdefault(speaker, None)
        c["speaker"] = speaker
        c["status"] = "dirty"
    return project


def cue_audio_path(cue):
    """试听和导出共用的有效音频路径。"""
    return cue.get("audio_path") if cue.get("status") == "ok" else None


def _cue_dir(project):
    d = config.OUTPUTS_DIR / "_cache" / project["id"]
    d.mkdir(parents=True, exist_ok=True)
    return d


def generate_cue(project, idx, seed_override=None, *, raise_on_error=False):
    """按该 cue 角色对应音色合成单条，写缓存 wav，置 audio_path/status。
    失败时清空音频引用并标记 error，单条重录可将异常交给界面提示。"""
    c = _cue(project, idx)
    params = dict(project.get("params") or {})
    if seed_override is not None:
        params["seed"] = seed_override
    try:
        ref = voice_library.get_audio_path(project["speakers"].get(c["speaker"]))
        audio, sr = tts_engine.synthesize_one(c["text"], project["lang"], ref, params)
        path = str(_cue_dir(project) / f"cue_{c['idx'] + 1:03d}.wav")
        sf.write(path, audio, sr)
    except Exception:
        c.update(status="error", audio_path=None)
        _LOG.exception("Subtitle cue %s failed (project %s)", idx, project["id"])
        if raise_on_error:
            raise
        return project
    c["audio_path"], c["status"] = path, "ok"
    return project


def generate_all_iter(project, progress_cb=None, cancel_check=None):
    """逐条生成 pending/dirty/error 的 cue；每条完成 yield 一次，供 UI 推进度/状态表。
    cancel_check 在每条开始前检查；返回 True 则停止，已完成的保留。"""
    todo = [c for c in project["cues"] if c["status"] in ("pending", "dirty", "error")]
    total = len(todo)
    for i, c in enumerate(todo):
        if cancel_check and cancel_check():
            return
        generate_cue(project, c["idx"])
        if progress_cb:
            progress_cb(i + 1, total)
        yield i + 1, total


def generate_all(project, progress_cb=None):
    """只生成 pending/dirty/error 的 cue（已 ok 的跳过，省时；error 在重点生成时重试）。"""
    for _ in generate_all_iter(project, progress_cb):
        pass
    return project


def reroll_cue(project, idx):
    """单条重录：强制以新随机种子(seed=0)重生，得到不同的一条。"""
    return generate_cue(project, idx, seed_override=0, raise_on_error=True)


def assemble(project):
    """读取各 cue 缓存音频，按时间轴拼成整段 + 对齐 SRT。返回 (wav, srt)。"""
    items = []
    for c in project["cues"]:
        path = cue_audio_path(c)
        if not path:
            continue
        audio, _sr = sf.read(path, dtype="float32")
        items.append({"start": c["start"], "end": c["end"],
                      "text": c["text"], "audio": audio})
    if not items:
        raise ValueError("还没有已生成的配音")
    source_name = project.get("source_name") or ""
    if source_name:
        return tts_engine.assemble_timeline(items, source_name=source_name)
    return tts_engine.assemble_timeline(items)
