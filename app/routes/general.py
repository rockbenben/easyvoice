from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from app import config, i18n, tts_engine as engine
from .common import sessions
from .voices import SEED_PRESET_KEYS, SEED_VOICE_KEYS, library

router = APIRouter()


@router.get("/config")
def config_title():
    return {"title": "EasyVoice"}


@router.get("/api/init")
def init():
    return dict(**library(), languages=config.SUPPORTED_LANGS, gpu=engine.is_gpu(),
                quality=engine.has_17b_downloaded(), split=engine._SPLIT_THRESHOLD,
                labels={**SEED_VOICE_KEYS, **SEED_PRESET_KEYS},
                translations={k: i18n.load(k) for k in i18n.LANGS})


@router.post("/api/exit")
def exit_app(request: Request):
    on_exit = request.app.state.on_exit
    if on_exit:
        on_exit()


@router.get("/api/output/{name:path}")
def output(name: str):
    path = (config.OUTPUTS_DIR / name).resolve()
    if (not path.is_relative_to(config.OUTPUTS_DIR.resolve())
            or path.suffix not in (".wav", ".mp4", ".srt") or not path.is_file()):
        raise HTTPException(404)
    return FileResponse(path, filename=path.name, content_disposition_type="inline")


@router.get("/api/{key}/progress")
async def progress(request: Request, key: UUID):
    return sessions(request).progress(key)


@router.post("/api/{key}/stop")
async def stop(request: Request, key: UUID):
    sessions(request).stop(key)
