import logging
from pathlib import Path
import re
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from app import i18n, tts_engine as engine, voice_library as voices
from app.schemas import Speech
from .common import generation_error, media, sessions
from .voices import SEED_VOICE_KEYS

router = APIRouter()
log = logging.getLogger(__name__)


@router.post("/api/{key}/speech")
def speech(request: Request, key: UUID, data: Speech):
    if not data.text.strip():
        raise HTTPException(400, "err.need_text" if data.voice_id else "err.need_text_voice")
    if not data.voice_id:
        raise HTTPException(400, "err.need_voice")
    with sessions(request).writing(key) as page:
        try:
            ref = voices.get_audio_path(data.voice_id)
            name = next(v["name"] for v in voices.list_voices() if v["id"] == data.voice_id)
        except (KeyError, StopIteration):
            raise HTTPException(404, "err.voice_missing")
        label = i18n.load(data.locale).get(SEED_VOICE_KEYS.get(name), name)

        def report(done, total):
            page.progress = dict(done=done, total=total)

        try:
            wav = engine.synthesize(**data.model_dump(exclude={"voice_id", "locale"}),
                                    ref_audio_path=ref, progress_cb=report,
                                    voice_name=re.split("[（(]", label)[0].strip())
        except Exception as error:
            log.exception("Speech generation failed")
            reason = generation_error(error) if Path(ref).exists() else "err.voice_missing"
            raise HTTPException(500, reason)
        return {"wav": media(wav)}
