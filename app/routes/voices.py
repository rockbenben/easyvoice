import subprocess
import threading

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app import presets, voice_library as voices
from app.engine import audio
from app.schemas import Preset, Settings
from .common import upload_path

router = APIRouter()
_preset_lock = threading.Lock()

SEED_VOICE_KEYS = {
    "低沉男声（中文朗读）": "seed.voice.zh_deep_male",
    "明亮女声（英文朗读）": "seed.voice.en_bright_female",
    "柔和女声（英文朗读）": "seed.voice.en_soft_female",
    "女声（法语朗读）": "seed.voice.fr_female",
    "沉稳男声（德语朗读）": "seed.voice.de_steady_male",
}

SEED_PRESET_KEYS = {
    "新闻播报（中文·稳定）": "seed.preset.news",
    "有声书旁白（中文·自然·偏慢）": "seed.preset.audiobook",
    "活泼短视频（中文·生动·偏快）": "seed.preset.short_video",
    "英文朗读示例（English·自然）": "seed.preset.en_sample",
    "德语朗读示例（Deutsch·自然）": "seed.preset.de_sample",
}
SEED_PRESET_ORDER = {name: i for i, name in enumerate(SEED_PRESET_KEYS)}


def library():
    with _preset_lock:
        names = presets.list_presets()
        names.sort(key=lambda n: SEED_PRESET_ORDER.get(n, -1))
        defaults = Settings().model_dump()
        saved = [{**defaults, **presets.get_preset(n), "_name": n} for n in names]
    return dict(voices=[dict(id=v["id"], name=v["name"]) for v in voices.list_voices()],
                presets=saved)


@router.get("/api/voices/{vid}")
def audition(vid: str):
    try:
        return FileResponse(voices.get_audio_path(vid))
    except KeyError:
        raise HTTPException(404, "err.voice_missing")


@router.post("/api/voices")
def add_voice(name: str, file: UploadFile):
    if not name.strip():
        raise HTTPException(400, "err.need_voice_name")
    with upload_path(file, ".audio") as src:
        dst = src + ".wav"
        try:
            audio.convert_reference(src, dst)
        except (OSError, subprocess.SubprocessError):
            raise HTTPException(400, "err.need_ref_audio")
        added = voices.add_voice(name, dst)
    return dict(**library(), selected=added["id"])


@router.post("/api/voices/order")
def reorder(order: list[str]):
    voices.reorder_voices(order)
    return library()


@router.patch("/api/voices/{vid}")
def rename(vid: str, name: str):
    if not name.strip():
        raise HTTPException(400, "err.need_voice_name")
    try:
        voices.rename_voice(vid, name)
    except KeyError:
        raise HTTPException(404, "err.voice_missing")
    return library()


@router.delete("/api/voices/{vid}")
def delete_voice(vid: str):
    voices.delete_voice(vid)
    return library()


@router.post("/api/presets")
def save(data: Preset):
    if not data.name.strip():
        raise HTTPException(400, "err.need_preset_name")
    with _preset_lock:
        try:
            presets.save_preset(data.name, data.model_dump(exclude={"name"}))
        except ValueError:
            raise HTTPException(409, "err.preset_collision")
    return library()


@router.delete("/api/presets")
def delete_preset(name: str):
    with _preset_lock:
        if name in presets.list_presets():
            presets.delete_preset(name)
    return library()
