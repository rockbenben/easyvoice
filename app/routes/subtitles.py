import logging
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, UploadFile

from app import dubbing_project as dub, output_files, video_mux
from app.schemas import Edit, Model
from app.subtitle import parser
from .common import generation_error, media, sessions, upload_path

router = APIRouter()
log = logging.getLogger(__name__)


def snapshot(page):
    p = page.current()
    return dict(speakers=p["speakers"].copy(), lang=p["lang"], dropped=p["dropped"],
                cues=[public_cue(c) for c in p["cues"]])


def public_cue(c):
    audio = dub.cue_audio_path(c)
    return dict(idx=c["idx"], start=c["start"], end=c["end"], speaker=c["speaker"],
                text=c["text"], status=c["status"], audio=media(audio) if audio else None)


def assemble(p, video=None, keep=False):
    skipped = sum(not dub.cue_audio_path(c) for c in p["cues"])
    if skipped == len(p["cues"]):
        raise HTTPException(409, "err.nothing_generated")
    wav, srt = dub.assemble(p)
    result = dict(wav=media(wav), srt=media(srt), skipped=skipped)
    if video:
        with upload_path(video, ".video") as src:
            out = video_mux.mux(src, wav, keep_original=keep, source_name=p["source_name"])
            result["video"] = media(out) if out else None
    return result


def auto_assemble(p, result):
    if any(dub.cue_audio_path(c) for c in p["cues"]):
        try:
            result["files"] = p["files"] = assemble(p)
        except Exception:
            log.exception("Could not assemble subtitles")
            result["error"] = "err.gen_failed"


@router.post("/api/{key}/parse")
def parse(request: Request, key: UUID, file: UploadFile, lang: str, voice_id: str, detect: bool = True):
    with sessions(request).writing(key) as page:
        try:
            content = parser.decode_subtitle_bytes(file.file.read())
        except UnicodeError:
            raise HTTPException(400, "err.subtitle_encoding")
        except OSError:
            raise HTTPException(400, "err.subtitle_read")
        p = dub.build_project(content, lang, voice_id, detect, output_files.source_stem(file.filename))
        if not p["cues"]:
            raise HTTPException(400, "err.no_cues")
        p.update(source_text=content, filename=file.filename or "subtitles.srt", detect=detect)
        page.project = p
        return snapshot(page)


@router.get("/api/{key}/project")
def restore(request: Request, key: UUID):
    with sessions(request).writing(key) as page:
        p = page.project
        if not p:
            return None
        for cue in p["cues"]:
            audio = dub.cue_audio_path(cue)
            if audio and not Path(audio).is_file():
                cue.update(status="pending", audio_path=None)
                p.pop("files", None)
        return dict(**snapshot(page), filename=p["filename"], source=p["source_text"],
                    detect=p["detect"], model=p["params"].get("model"), files=p.get("files"))


@router.delete("/api/{key}/project")
def clear(request: Request, key: UUID):
    with sessions(request).writing(key) as page:
        page.project = None


@router.patch("/api/{key}/language")
def language(request: Request, key: UUID, lang: str):
    with sessions(request).writing(key) as page:
        p = page.current()
        if p["lang"] != lang:
            p["lang"] = lang
            p.pop("files", None)
            for cue in p["cues"]:
                if cue["status"] == "ok":
                    cue["status"] = "dirty"
        return snapshot(page)


@router.patch("/api/{key}/role")
def role(request: Request, key: UUID, speaker: str, voice_id: str):
    with sessions(request).writing(key) as page:
        p = page.current()
        if speaker not in p["speakers"]:
            raise HTTPException(400, "sub.select_hint")
        dub.set_speaker_voice(p, speaker, voice_id)
        p.pop("files", None)
        return snapshot(page)


@router.patch("/api/{key}/cue")
def edit(request: Request, key: UUID, data: Edit):
    with sessions(request).writing(key) as page:
        p = page.current()
        if data.idx >= len(p["cues"]) or data.speaker not in p["speakers"]:
            raise HTTPException(400, "sub.select_hint")
        if not data.text.strip():
            raise HTTPException(400, "err.empty_cue")
        dub.set_cue_text(p, data.idx, data.text)
        p.pop("files", None)
        dub.set_cue_speaker(p, data.idx, data.speaker)
        error = None
        if data.reroll:
            p["params"]["model"] = data.model
            try:
                dub.reroll_cue(p, data.idx)
            except Exception as exc:
                error = generation_error(exc)
        result = dict(**snapshot(page), error=error)
        if data.reroll and not error:
            auto_assemble(p, result)
        return result


@router.post("/api/{key}/generate")
def generate(request: Request, key: UUID, model: Model):
    with sessions(request).writing(key) as page:
        p = page.current()
        p["params"]["model"] = model
        p.pop("files", None)
        todo = [c for c in p["cues"] if c["status"] != "ok"]
        page.progress = dict(done=0, total=len(todo))
        for done, total in dub.generate_all_iter(p, cancel_check=page.stop.is_set):
            page.progress = dict(done=done, total=total, cue=public_cue(todo[done-1]))
        result = snapshot(page)
        result.update(stopped=page.stop.is_set(), failed=sum(
            c["status"] == "error" for c in p["cues"]))
        auto_assemble(p, result)
        return result


@router.post("/api/{key}/export")
def export(request: Request, key: UUID, keep: bool = False, video: UploadFile | None = None):
    with sessions(request).writing(key) as page:
        p = page.current()
        p["files"] = assemble(p, video, keep)
        return p["files"]
