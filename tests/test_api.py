import subprocess
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import api, config, i18n, presets, seed, tts_engine, voice_library

SRT = "1\n00:00:00,000 --> 00:00:02,000\n甲：你好\n\n2\n00:00:02,000 --> 00:00:04,000\n乙：欢迎\n"
PAGE = f"/api/{uuid.uuid4()}/"


@pytest.fixture
def client(tmp_path, monkeypatch):
    for name in ("VOICES_DIR", "PRESETS_DIR", "OUTPUTS_DIR"):
        monkeypatch.setattr(config, name, tmp_path / name)
    config.ensure_dirs()
    seed.seed_defaults()
    monkeypatch.setattr(tts_engine, "is_gpu", lambda: False)
    monkeypatch.setattr(tts_engine, "synthesize_one", lambda *_: (np.ones(480), 24000))
    with TestClient(api.create_app(), headers={"X-EasyVoice": "1"}) as session:
        yield session


@pytest.fixture
def voice(client):
    return voice_library.list_voices()[0]["id"]


def parse(client, content=SRT.encode(), detect=True):
    return client.post(PAGE + "parse", params=dict(lang="auto", detect=detect,
                       voice_id=voice_library.list_voices()[0]["id"]),
                       files={"file": ("电影.srt", content)})


def test_init_and_origin_guard(client, monkeypatch):
    assert client.get("/config").json()["title"] == "EasyVoice"
    data = client.get("/api/init").json()
    assert set(data["translations"]) == set(i18n.LANGS)
    assert data["translations"]["en"][data["labels"][data["voices"][0]["name"]]] == "Deep Male (Chinese)"
    assert data["translations"]["zh-Hans"]["sub.unsaved"].startswith("这条字幕有未保存")
    assert "内存不足" in data["translations"]["zh-Hans"]["err.gen_oom"]
    assert "已解析" in data["translations"]["zh-Hans"]["sub.parsed_done"]
    assert client.post("/api/exit", headers={"X-EasyVoice": ""}).status_code == 403
    assert client.get("/config", headers={"host": "example.org"}).status_code == 400


def test_voice_library(client, monkeypatch):
    def transcode(cmd, **kwargs):
        Path(cmd[-1]).write_bytes(b"audio")

    monkeypatch.setattr(subprocess, "run", transcode)
    data = client.post("/api/voices?name=New", files={"file": ("test.webm", b"data")}).json()
    vid = data["selected"]
    assert data["voices"][0]["id"] == vid
    url = "/api/voices/" + vid
    assert client.get(url).content == b"audio"
    assert client.patch(url + "?name=Renamed").json()["voices"][0]["name"] == "Renamed"
    ids = [v["id"] for v in data["voices"]]
    assert client.post("/api/voices/order", json=ids[::-1]).json()["voices"][-1]["id"] == vid
    assert len(client.delete(url).json()["voices"]) == 5
    assert client.get(url).status_code == 404


def test_legacy_preset_defaults(client, voice):
    presets.save_preset("legacy", {"lang": "english", "voice_id": voice})
    old = client.get("/api/init").json()["presets"][0]
    assert old == dict(_name="legacy", lang="english", voice_id=voice,
                       temperature=.9, top_p=.9, speed=1)


def test_preset_round_trip(client, voice):
    data = dict(name="Test!", lang="english", voice_id=voice, temperature=.8, top_p=.86, speed=.95)
    result = client.post("/api/presets", json=data).json()["presets"][0]
    assert result.pop("_name") == data.pop("name")
    assert result == data
    assert client.post("/api/presets", json=dict(data, name="Test?")).status_code == 409
    assert len(client.delete("/api/presets?name=Test!").json()["presets"]) == 5


def test_speech_parameters_and_range(client, monkeypatch, voice):
    params = dict(text="Hello", lang="auto", top_p=.8, temperature=1.2, seed=777,
                  speed=1.1, model="1.7b", top_k=5, repetition_penalty=1.2, max_new_tokens=750)

    def synth(**kwargs):
        assert kwargs["voice_name"] == "Deep Male"
        assert all(kwargs[k] == v for k, v in params.items())
        assert kwargs["ref_audio_path"] == voice_library.get_audio_path(voice)
        kwargs["progress_cb"](5, 5)
        path = config.OUTPUTS_DIR / "音频 1.wav"
        path.write_bytes(b"abcdef")
        return str(path)

    monkeypatch.setattr(tts_engine, "synthesize", synth)
    response = client.post(PAGE+"speech", json=dict(params, voice_id=voice, locale="en"))
    url = response.json()["wav"]
    partial = client.get(url, headers={"Range": "bytes=1-3"})
    assert partial.status_code == 206 and partial.content == b"bcd"
    (config.OUTPUTS_DIR.parent / "secret.wav").touch()
    assert client.get("/api/output/%2e%2e/secret.wav").status_code == 404


@pytest.mark.parametrize("message,reason", [
    ("out of memory", "err.gen_oom"), ("CUBLAS_STATUS_ALLOC_FAILED", "err.gen_oom"),
    ("OOM", "err.gen_oom"), ("internal traceback", "err.gen_failed"),
])
def test_speech_failure(client, monkeypatch, voice, message, reason):
    def fail(**kwargs):
        raise RuntimeError(message)

    monkeypatch.setattr(tts_engine, "synthesize", fail)
    result = client.post(PAGE+"speech", json=dict(text="test", voice_id=voice))
    assert result.json() == {"detail": reason}
    assert client.post(PAGE+"speech", json=dict(text=" ", voice_id=voice)).json()["detail"] == "err.need_text"
    assert client.post(PAGE+"speech", json=dict(text="hello", voice_id="missing")).json()["detail"] == "err.voice_missing"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "utf-32", "gbk"])
def test_parse(client, encoding):
    result = parse(client, (SRT.replace("欢迎", "欢迎使用易声，这是中文字幕编码自动转换测试。") * 8).encode(encoding)).json()
    assert list(result["speakers"]) == ["甲", "乙"]
    assert result["cues"][0]["text"] == "你好"
    assert parse(client, detect=False).json()["cues"][0]["text"] == "甲：你好"


def test_parse_errors(client):
    assert parse(client, (SRT*8).encode("gbk")).json()["detail"] == "err.subtitle_encoding"
    assert parse(client, bytes(range(256))).json()["detail"] == "err.subtitle_encoding"
    assert parse(client, b"invalid").json()["detail"] == "err.no_cues"


def test_page_isolation_edit_reroll_and_export(client):
    parse(client)
    assert client.post(f"/api/{uuid.uuid4()}/export").json()["detail"] == "err.no_project"
    assert client.post(PAGE+"export").json()["detail"] == "err.nothing_generated"
    edit = dict(idx=0, speaker="甲", text="edited", reroll=True, model="1.7b")
    result = client.patch(PAGE+"cue", json=edit).json()
    assert result["cues"][0]["status"] == "ok"
    assert "edited" in client.get(result["files"]["srt"]).text
    assert client.get(result["cues"][0]["audio"]).content.startswith(b"RIFF")
    assert client.post(PAGE+"export").json()["skipped"] == 1
    result = client.patch(PAGE+"cue", json=dict(edit, reroll=False, text=" edited ")).json()
    assert result["cues"][0]["status"] == "ok"
    result = client.patch(PAGE+"language?lang=english").json()
    assert result["cues"][0]["status"] == "dirty" and not result["cues"][0]["audio"]
    assert list(result["speakers"]) == ["甲", "乙"]
    result = client.patch(PAGE+"role", params=dict(speaker="乙", voice_id="missing")).json()
    assert result["cues"][1]["status"] == "dirty"
    result = client.post(PAGE+"generate?model=0.6b").json()
    assert result["failed"] == 1 and result["files"]["skipped"] == 1
    assert result["cues"][1]["status"] == "error"


def test_stop_during_generation_and_resume(client, monkeypatch):
    parse(client)
    started, release = threading.Event(), threading.Event()
    calls = []

    def synth(text, lang, ref, params):
        calls.append((text, params["model"]))
        started.set()
        assert release.wait(5)
        return np.zeros(240), 24000

    monkeypatch.setattr(tts_engine, "synthesize_one", synth)
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(client.post, PAGE+"generate?model=1.7b")
        try:
            assert started.wait(3)
            assert client.get(PAGE+"progress").json() == {"done": 0, "total": 2}
            assert client.get(PAGE+"project").status_code == 409
            assert client.delete(PAGE+"project").status_code == 409
            assert parse(client).status_code == 409
            assert client.patch(PAGE+"language?lang=german").status_code == 409
            assert client.post(PAGE+"generate?model=1.7b").status_code == 409
            assert client.post(PAGE+"stop").is_success
        finally:
            release.set()
        result = pending.result().json()
    assert result["stopped"] and result["files"]["skipped"] == 1
    assert [c["status"] for c in result["cues"]] == ["ok", "pending"]
    assert client.post(PAGE+"generate?model=0.6b").json()["files"]["skipped"] == 0
    assert calls == [("你好", "1.7b"), ("欢迎", "0.6b")]


@pytest.mark.parametrize("reroll", [False, True])
def test_reject_empty_edit_before_changing_project(client, reroll):
    parse(client)
    edit = dict(idx=0, speaker="乙", text=" \n ", reroll=reroll)
    result = client.patch(PAGE + "cue", json=edit)
    assert result.status_code == 400
    assert result.json()["detail"] == "err.empty_cue"
    cue = client.patch(PAGE + "language?lang=auto").json()["cues"][0]
    assert (cue["speaker"], cue["text"], cue["status"]) == ("甲", "你好", "pending")


@pytest.mark.parametrize("fmt", ["srt", "vtt"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_funasr_export_contract(client, fmt, encoding):
    # Same bytes as funasr-subtitle backend/tests/fixtures/dialogue.{srt,vtt}.
    sample = Path(__file__).parent / "fixtures" / f"dialogue.{fmt}"
    raw = sample.read_text(encoding="utf8").replace("\n", "\r\n").encode(encoding)
    result = parse(client, raw).json()
    assert result["dropped"] == 0
    assert [(c["speaker"], c["text"], round(c["start"]*1000), round(c["end"]*1000))
            for c in result["cues"]] == [
        ("spk0", "大家好！", 120, 1250),
        ("Jane Doe", "Café & tea: 50% ☕", 2000, 3220),
        ("主持人", "再见。", 3599999, 3600123),
        ("默认", "12:30", 3601000, 3602000),
    ]


def test_project_recovery_and_clear(client):
    assert client.get(PAGE+"project").json() is None
    parse(client)
    edit = dict(idx=0, speaker="乙", text="改好了", reroll=True, model="1.7b")
    changed = client.patch(PAGE+"cue", json=edit).json()
    saved = client.get(PAGE+"project").json()
    assert saved["cues"] == changed["cues"]
    assert saved["model"] == "1.7b" and saved["detect"]
    assert saved["filename"] == "电影.srt" and saved["source"] == SRT
    assert saved["files"] == changed["files"]
    assert client.get(f"/api/{uuid.uuid4()}/project").json() is None
    assert parse(client, b"invalid").status_code == 400
    assert client.get(PAGE+"project").json() == saved
    client.patch(PAGE+"language?lang=english")
    assert client.get(PAGE+"project").json()["files"] is None
    assert client.delete(PAGE+"project").is_success
    assert client.get(PAGE+"project").json() is None


def test_restore_missing_audio_preserves_saved_edits(client):
    parse(client)
    client.patch(PAGE+"cue", json=dict(idx=0, speaker="甲", text="校对过", reroll=True))
    next((config.OUTPUTS_DIR / "_cache").glob("*/cue_001.wav")).unlink()
    saved = client.get(PAGE+"project").json()
    assert saved["cues"][0]["text"] == "校对过"
    assert saved["cues"][0]["status"] == "pending"
    assert saved["files"] is None
