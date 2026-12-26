import numpy as np
from app import tts_engine as te
from app.engine import audio as processing, inference, models as model_store
from app.subtitle import formatter


def test_synthesize_writes_wav(tmp_path, monkeypatch):
    monkeypatch.setattr(te.config, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)

    captured_kwargs = {}

    def _mock_raw(text, lang, ref, device, model_id, temperature=0.9, top_p=0.9, **kwargs):
        captured_kwargs["temperature"] = temperature
        captured_kwargs["top_p"] = top_p
        return [np.zeros(2400, dtype=np.float32)], 24000

    monkeypatch.setattr(inference, "_raw_synthesize", _mock_raw)
    out = te.synthesize("你好", "chinese", str(tmp_path / "ref.wav"),
                        temperature=0.7, top_p=0.85)
    assert out.endswith(".wav")
    import os; assert os.path.getsize(out) > 0
    import soundfile as sf
    info = sf.info(out)
    assert info.samplerate == 24000
    assert info.frames > 0
    # Verify temperature/top_p were forwarded
    assert captured_kwargs["temperature"] == 0.7
    assert captured_kwargs["top_p"] == 0.85


def test_synthesize_calls_apply_speed_when_speed_not_1(tmp_path, monkeypatch):
    """When speed != 1.0, _apply_speed must be called; when speed == 1.0, it must NOT."""
    monkeypatch.setattr(te.config, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)
    monkeypatch.setattr(inference, "_raw_synthesize",
                        lambda *a, **k: ([np.zeros(2400, dtype=np.float32)], 24000))

    apply_speed_calls = []

    def _mock_apply_speed(wav_path, speed):
        apply_speed_calls.append((wav_path, speed))
        return wav_path + ".sped"

    monkeypatch.setattr(processing, "_apply_speed", _mock_apply_speed)

    # speed=1.5 → _apply_speed invoked
    apply_speed_calls.clear()
    te.synthesize("hello", "english", str(tmp_path / "ref.wav"), speed=1.5)
    assert len(apply_speed_calls) == 1
    assert apply_speed_calls[0][1] == 1.5

    # speed=1.0 → _apply_speed NOT invoked
    apply_speed_calls.clear()
    te.synthesize("hello", "english", str(tmp_path / "ref.wav"), speed=1.0)
    assert len(apply_speed_calls) == 0


def test_normalize_traditional_to_simplified():
    assert te.normalize_text("發財與麵條", "chinese") == "发财与面条"


def test_normalize_non_chinese_untouched():
    assert te.normalize_text("Bonjour", "french") == "Bonjour"


def test_apply_speed_graceful_error_fallback(monkeypatch):
    """_apply_speed should return the original path unchanged when ffmpeg fails (FileNotFoundError)."""
    def _mock_subprocess_run(*args, **kwargs):
        raise FileNotFoundError("ffmpeg not found")

    monkeypatch.setattr(processing.subprocess, "run", _mock_subprocess_run)

    original_path = "/some/in.wav"
    result = processing._apply_speed(original_path, 1.5)
    assert result == original_path


def test_split_text_chunks_and_lossless():
    short = te._split_text("你好。", 200)
    assert short == ["你好。"]                       # 短文本不切
    long = "句子一。" * 100                           # 400 字
    chunks = te._split_text(long, 50)
    assert len(chunks) > 1
    assert all(len(c) <= 50 for c in chunks)         # 每块不超限
    assert "".join(chunks) == long                   # 不丢字


def test_synthesize_splits_and_concatenates(tmp_path, monkeypatch):
    monkeypatch.setattr(te.config, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)
    calls = []

    def _mock_raw(text, *a, **k):
        calls.append(text)
        return [np.zeros(1200, dtype=np.float32)], 24000   # 每段 0.05s

    monkeypatch.setattr(inference, "_raw_synthesize", _mock_raw)
    out = te.synthesize("测试句子。" * 80, "chinese", "ref.wav")   # 400 字 → 多段
    assert len(calls) > 1
    import soundfile as sf
    assert sf.info(out).frames > 1200                  # 拼接(含段间停顿)后比单段长


def test_warmup_calls_load(monkeypatch):
    loaded = []
    monkeypatch.setattr(inference, "resolve_model_pref", lambda pref: ("cpu", "m"))
    monkeypatch.setattr(inference, "_load", lambda mid, dev: loaded.append((mid, dev)))
    te.warmup()
    assert loaded == [("m", "cpu")]


def test_parse_subtitles_srt_vtt_lrc():
    srt = "1\n00:00:01,000 --> 00:00:03,000\n你好世界\n\n2\n00:00:04,000 --> 00:00:06,500\n第二句\n"
    c = te.parse_subtitles(srt)
    assert len(c) == 2
    assert c[0]["start"] == 1.0 and c[0]["end"] == 3.0 and c[0]["text"] == "你好世界"
    assert c[1]["start"] == 4.0 and c[1]["end"] == 6.5
    v = te.parse_subtitles("WEBVTT\n\n00:00:00.500 --> 00:00:02.000\nHello\n")
    assert len(v) == 1 and v[0]["start"] == 0.5 and v[0]["text"] == "Hello"
    lrc = te.parse_subtitles("[00:01.00]第一行\n[00:03.50]第二行\n")
    assert len(lrc) == 2 and lrc[0]["start"] == 1.0 and lrc[0]["end"] == 3.5 and lrc[1]["start"] == 3.5


def test_lrc_expands_repeated_tags_and_scales_fractional_seconds():
    cues = te.parse_subtitles(
        "[ar:Artist]\n[00:03.250] [00:01.5]重复歌词\n[00:02:05]中间一句\n[00:06]结尾\n"
    )
    assert [(c["start"], c["end"], c["text"]) for c in cues] == [
        (1.5, 2.05, "重复歌词"),
        (2.05, 3.25, "中间一句"),
        (3.25, 6.0, "重复歌词"),
        (6.0, 10.0, "结尾"),
    ]


def test_parse_subtitles_drops_absurd_timestamps():
    # 异常/恶意时间戳(如 99:00:00)若保留，时间轴缓冲会被撑到几十 GB → MemoryError
    srt = ("1\n99:00:00,000 --> 99:00:05,000\n你好\n\n"
           "2\n00:00:01,000 --> 00:00:02,000\n世界\n")
    cues = te.parse_subtitles(srt)
    starts = [c["start"] for c in cues]
    assert 1.0 in starts                         # 正常字幕保留
    assert 356400.0 not in starts                # 99h 的异常时间戳被丢弃
    assert all(0 <= s < 6 * 3600 for s in starts)


def test_parse_subtitles_ex_reports_dropped_count():
    # 超 6h 上限的条数要回报，供 UI 提示，避免长字幕被静默截断
    srt = ("1\n99:00:00,000 --> 99:00:05,000\n你好\n\n"
           "2\n00:00:01,000 --> 00:00:02,000\n世界\n")
    cues, dropped = te.parse_subtitles_ex(srt)
    assert dropped == 1 and len(cues) == 1 and cues[0]["text"] == "世界"
    cues2, dropped2 = te.parse_subtitles_ex("1\n00:00:01,000 --> 00:00:02,000\nA\n")
    assert dropped2 == 0 and len(cues2) == 1


def test_cues_to_srt_format():
    srt = te.cues_to_srt([(0.0, 1.5, "hi"), (2.0, 1.0, "yo")])
    assert "00:00:00,000 --> 00:00:01,500" in srt
    assert "00:00:02,000 --> 00:00:03,000" in srt
    assert "hi" in srt and "yo" in srt


def _make_model_dir(path):
    (path / "speech_tokenizer").mkdir(parents=True)
    for name in ("config.json", "model.safetensors", "speech_tokenizer/model.safetensors"):
        (path / name).write_bytes(b"x")


def test_ensure_model_skips_when_present(monkeypatch, tmp_path):
    import sys, types
    from app import tts_engine, config
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    _make_model_dir(tmp_path / "Qwen" / "Qwen3-TTS-12Hz-0___6B-Base")
    called = {"n": 0}
    fake = types.ModuleType("modelscope")
    fake.snapshot_download = lambda *a, **k: (called.__setitem__("n", called["n"] + 1), "X")[1]
    monkeypatch.setitem(sys.modules, "modelscope", fake)
    out = tts_engine.ensure_model("Qwen/Qwen3-TTS-12Hz-0.6B-Base")
    assert called["n"] == 0
    assert out.endswith("Qwen3-TTS-12Hz-0___6B-Base")


def test_ensure_model_downloads_when_absent(monkeypatch, tmp_path):
    import sys, types
    from app import tts_engine, config
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setenv("MODELSCOPE_CACHE", str(tmp_path))
    monkeypatch.setattr(model_store, "_DOWNLOADED_DIRS", {})
    called = {"id": None}
    fake = types.ModuleType("modelscope")
    def _dl(model_id, *a, **k):
        called["id"] = model_id
        actual = tmp_path / "downloaded"
        _make_model_dir(actual)
        return str(actual)
    fake.snapshot_download = _dl
    monkeypatch.setitem(sys.modules, "modelscope", fake)
    out = tts_engine.ensure_model("Qwen/Qwen3-TTS-12Hz-0.6B-Base")
    assert called["id"] == "Qwen/Qwen3-TTS-12Hz-0.6B-Base"
    assert out.endswith("downloaded")
    loaded = []
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    monkeypatch.setattr(inference, "_load", lambda source, device: loaded.append(source))
    tts_engine.warmup()
    assert loaded == [out]
    assert inference._prep_generation("0.6b", 0) == ("cpu", out, None)


def test_windows_model_download_serializes_cache_writes(monkeypatch, tmp_path):
    import os
    import sys
    from types import SimpleNamespace
    from unittest.mock import Mock

    model_id = te.config.MODEL_06B
    downloaded = tmp_path / "models" / model_id.replace(".", "___")
    def download_model(*args, **kwargs):
        _make_model_dir(downloaded)
        return str(downloaded)

    download = Mock(side_effect=download_model)
    monkeypatch.setenv("MODELSCOPE_CACHE", str(tmp_path))
    monkeypatch.setattr(te.config, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(model_store, "_DOWNLOADED_DIRS", {})
    monkeypatch.setattr(model_store, "os", SimpleNamespace(name="nt", environ=os.environ))
    monkeypatch.setitem(sys.modules, "modelscope", SimpleNamespace(snapshot_download=download))

    assert te.ensure_model(model_id) == str(downloaded)
    download.assert_called_once_with(model_id, cache_dir=str(tmp_path / "models"), max_workers=1)


def test_model_resolver_reuses_configured_cache_after_restart(monkeypatch, tmp_path):
    from app import config

    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "bundle" / "models")
    monkeypatch.setattr(model_store, "_DOWNLOADED_DIRS", {})
    cache = tmp_path / "custom cache"
    monkeypatch.setenv("MODELSCOPE_CACHE", str(cache))
    for model_id, root in ((config.MODEL_06B, cache), (config.MODEL_17B, cache / "models")):
        path = root / model_id.replace(".", "___")
        _make_model_dir(path)
        assert te.resolve_model_dir(model_id) == str(path)
    assert te.has_17b_downloaded()


def test_partial_model_cache_is_not_treated_as_downloaded(monkeypatch, tmp_path):
    monkeypatch.setattr(te.config, "MODELS_DIR", tmp_path)
    monkeypatch.setenv("MODELSCOPE_CACHE", str(tmp_path))
    partial = tmp_path / "models" / te.config.MODEL_17B.replace(".", "___")
    partial.mkdir(parents=True)
    (partial / "config.json").touch()
    assert not te.has_17b_downloaded()


def test_model_resolver_reuses_modelscope_snapshot_without_a_legacy_link(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace
    from unittest.mock import Mock

    model_id = te.config.MODEL_06B
    cache = tmp_path / "cache"
    sdk_root = cache / "models"
    snapshot = sdk_root / "models" / model_id.replace("/", "--") / "snapshots" / "master"
    _make_model_dir(snapshot)
    monkeypatch.setenv("MODELSCOPE_CACHE", str(cache))
    monkeypatch.setattr(te.config, "MODELS_DIR", tmp_path / "bundle")
    monkeypatch.setattr(model_store, "_DOWNLOADED_DIRS", {})
    resolve = Mock(return_value=snapshot)
    download = Mock(side_effect=AssertionError("Downloaded again after restart"))
    monkeypatch.setitem(sys.modules, "modelscope", SimpleNamespace(snapshot_download=download))
    monkeypatch.setitem(sys.modules, "modelscope.hub.cache_manager",
                        SimpleNamespace(resolve_cached_snapshot=resolve))
    monkeypatch.setitem(sys.modules, "modelscope_hub.errors", SimpleNamespace(CacheError=ValueError))

    assert te.ensure_model(model_id) == str(snapshot)
    resolve.assert_called_once_with(model_id, cache_dir=sdk_root)
    download.assert_not_called()

    (snapshot / "speech_tokenizer/model.safetensors").unlink()
    assert te.resolve_model_dir(model_id) == model_id


def test_ensure_model_raises_clear_error_on_failure(monkeypatch, tmp_path):
    import sys, types, pytest
    from app import tts_engine, config
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setenv("MODELSCOPE_CACHE", str(tmp_path))
    fake = types.ModuleType("modelscope")
    def _boom(*a, **k):
        raise OSError("network down")
    fake.snapshot_download = _boom
    monkeypatch.setitem(sys.modules, "modelscope", fake)
    with pytest.raises(RuntimeError) as ei:
        tts_engine.ensure_model("Qwen/Qwen3-TTS-12Hz-0.6B-Base")
    assert "网络" in str(ei.value) or "network" in str(ei.value).lower()


def test_add_bundled_ffmpeg_to_path_prepends_dir(monkeypatch, tmp_path):
    import os
    from app import tts_engine, config
    ff = tmp_path / "ffmpeg" / "ffmpeg.exe"
    ff.parent.mkdir(parents=True)
    ff.write_bytes(b"")
    monkeypatch.setattr(config, "ROOT", tmp_path)        # 让 _ffmpeg_exe 命中随包副本
    monkeypatch.setenv("PATH", "PREEXISTING")    # 不含 os.pathsep，跨平台(Linux ':' / Windows ';')都安全
    tts_engine.add_bundled_ffmpeg_to_path()
    parts = os.environ["PATH"].split(os.pathsep)
    assert parts[0] == str(ff.parent)                    # 随包 ffmpeg 目录被前置
    assert "PREEXISTING" in parts                        # 原 PATH 保留


def test_add_bundled_ffmpeg_to_path_idempotent(monkeypatch, tmp_path):
    import os
    from app import tts_engine, config
    ff = tmp_path / "ffmpeg" / "ffmpeg.exe"
    ff.parent.mkdir(parents=True)
    ff.write_bytes(b"")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setenv("PATH", "PREEXISTING")    # 不含 os.pathsep，跨平台(Linux ':' / Windows ';')都安全
    tts_engine.add_bundled_ffmpeg_to_path()
    tts_engine.add_bundled_ffmpeg_to_path()              # 再调一次不应重复添加
    parts = os.environ["PATH"].split(os.pathsep)
    assert parts.count(str(ff.parent)) == 1


def test_synthesize_one_trims_and_caps(monkeypatch):
    from app import tts_engine as te
    import numpy as np
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)
    seen = {}

    class _Fake:
        def generate_voice_clone(self, text, max_new_tokens, **k):
            seen["text"] = text
            seen["cap"] = max_new_tokens
            seg = np.concatenate([np.zeros(24000, np.float32),          # 1s 前导静音
                                  np.full(12000, 0.5, np.float32)])     # 0.5s 有声
            return [seg], 24000

    monkeypatch.setattr(inference, "_load", lambda mid, dev: _Fake())
    audio, sr = te.synthesize_one("你好", "chinese", "ref.wav",
                                  {"max_new_tokens": 99999})
    assert sr == 24000
    assert seen["text"] == "你好"                 # 单条字符串，非 list
    assert seen["cap"] <= 99999 and seen["cap"] >= 80   # 按文本长度封顶
    first = int(np.nonzero(np.abs(audio) > 0.01)[0][0]) / sr
    assert first < 0.2                             # 前导静音已修剪


def test_assemble_timeline_places_and_compresses(tmp_path, monkeypatch):
    from app import tts_engine as te
    import numpy as np, soundfile as sf
    monkeypatch.setattr(te.config, "OUTPUTS_DIR", tmp_path)
    items = [
        {"start": 0.0, "end": 1.0, "text": "a", "audio": np.full(2400, 0.4, np.float32)},   # 0.1s
        {"start": 2.0, "end": 3.0, "text": "b", "audio": np.full(2400, 0.4, np.float32)},
    ]
    wav, srt = te.assemble_timeline(items)
    assert abs(sf.info(wav).duration - 2.1) < 0.05    # 第二条 2.0s 起 + 0.1s
    body = open(srt, encoding="utf-8").read()
    assert "-->" in body and "a" in body and "b" in body


def test_resolve_model_pref_cpu_forces_06b(monkeypatch):
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    for pref in ("auto", "0.6b", "1.7b"):
        assert te.resolve_model_pref(pref) == ("cpu", te.config.MODEL_06B)


def test_resolve_model_pref_gpu_explicit_and_auto(monkeypatch):
    monkeypatch.setattr(inference, "_cuda_available", lambda: True)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)
    assert te.resolve_model_pref("0.6b") == ("cuda", te.config.MODEL_06B)
    assert te.resolve_model_pref("1.7b") == ("cuda", te.config.MODEL_17B)
    assert te.resolve_model_pref("auto") == ("cuda", te.config.MODEL_06B)   # 无 1.7B → 0.6B
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: True)
    assert te.resolve_model_pref("auto") == ("cuda", te.config.MODEL_17B)   # 有 1.7B → 1.7B


def test_synthesize_routes_model_pref_to_17b(tmp_path, monkeypatch):
    monkeypatch.setattr(te.config, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(inference, "_cuda_available", lambda: True)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)
    ensured = []
    source = str(tmp_path / "downloaded-17b")

    def ensure(mid):
        ensured.append(mid)
        return source

    monkeypatch.setattr(model_store, "ensure_model", ensure)
    seen = {}

    def _mock_raw(text, lang, ref, device, model_id, **k):
        seen["model_id"] = model_id
        seen["device"] = device
        return [np.zeros(2400, np.float32)], 24000

    monkeypatch.setattr(inference, "_raw_synthesize", _mock_raw)
    te.synthesize("hi", "english", "ref.wav", model="1.7b")
    assert seen["model_id"] == source and seen["device"] == "cuda"
    assert ensured == [te.config.MODEL_17B]


def test_synthesize_one_routes_model_pref(monkeypatch, tmp_path):
    monkeypatch.setattr(inference, "_cuda_available", lambda: True)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)
    source = str(tmp_path / "downloaded-17b")
    monkeypatch.setattr(model_store, "ensure_model", lambda mid: source)
    seen = {}

    class _Fake:
        def generate_voice_clone(self, text, **k):
            return [np.zeros(2400, np.float32)], 24000

    def _mock_load(mid, dev):
        seen["model_id"] = mid
        return _Fake()

    monkeypatch.setattr(inference, "_load", _mock_load)
    te.synthesize_one("hi", "english", "ref.wav", {"model": "1.7b"})
    assert seen["model_id"] == source


def test_atempo_np_returns_original_on_write_failure(monkeypatch):
    sr = 24000
    audio = np.full(sr, 0.4, np.float32)
    def _boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(te.sf, "write", _boom)
    out = processing._atempo_np(audio, sr, 1.5)          # ratio 1.5 → would process
    assert np.array_equal(out, audio)            # graceful: original returned, no raise


def test_fmt_srt_ts_carries_to_minute():
    assert formatter._fmt_srt_ts(119.9999) == "00:02:00,000"   # not "00:01:60,000"
    assert formatter._fmt_srt_ts(1.5) == "00:00:01,500"
    assert formatter._fmt_srt_ts(3661.25) == "01:01:01,250"


def test_synthesize_handles_whitespace_over_threshold(tmp_path, monkeypatch):
    monkeypatch.setattr(te.config, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)
    monkeypatch.setattr(inference, "_raw_synthesize",
                        lambda *a, **k: ([np.zeros(2400, np.float32)], 24000))
    out = te.synthesize(" " * 201, "chinese", "ref.wav")   # was a crash
    assert out.endswith(".wav")


def test_parse_subtitles_strips_bom_lrc():
    cues = te.parse_subtitles("﻿[00:01.00]第一行\n[00:03.50]第二行\n")
    assert len(cues) == 2 and cues[0]["text"] == "第一行"   # BOM 不再吞掉首行


def test_parse_subtitles_bom_srt_unaffected():
    c = te.parse_subtitles("﻿1\n00:00:01,000 --> 00:00:02,000\n你好\n")
    assert len(c) == 1 and c[0]["text"] == "你好"

def test_infer_lock_serializes_concurrent_forward(monkeypatch):
    """跨 Tab 并发生成时，两条线程不得同时进入 model.generate_voice_clone。
    用会检测重入的假模型：若锁失效，overlap 会被置位。"""
    import threading, time

    state = {"inside": 0, "overlap": False}
    lock = threading.Lock()

    class _FakeModel:
        def generate_voice_clone(self, **kwargs):
            with lock:
                state["inside"] += 1
                if state["inside"] > 1:
                    state["overlap"] = True
            time.sleep(0.05)                       # 拉长窗口，让真并发有机会重叠
            with lock:
                state["inside"] -= 1
            return [np.zeros(2400, dtype=np.float32)], 24000

    monkeypatch.setattr(inference, "_load", lambda model_id, device: _FakeModel())
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)

    def _worker():
        te.synthesize_one("hi", "english", "ref.wav")

    threads = [threading.Thread(target=_worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert state["overlap"] is False, "并发前向发生重叠 —— _INFER_LOCK 未生效"


def test_voice_clone_prompt_cached_across_chunks_and_cues(tmp_path, monkeypatch):
    """长文本多段切块与后续单句复用同一参考音频时，只提取一次音色特征。"""
    from collections import OrderedDict

    ref = tmp_path / "voice.wav"
    ref.write_bytes(b"RIFF-fake-wav-v1")
    monkeypatch.setattr(te.config, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)
    monkeypatch.setattr(inference, "_PROMPT_CACHE", OrderedDict())

    prompt_calls = []
    gen_calls = []

    class _FakeModel:
        def create_voice_clone_prompt(self, ref_audio, x_vector_only_mode=False):
            prompt_calls.append((ref_audio, x_vector_only_mode))
            return [f"prompt-{len(prompt_calls)}"]

        def generate_voice_clone(self, **kwargs):
            gen_calls.append(kwargs)
            return [np.full(2400, 0.2, dtype=np.float32)], 24000

    model = _FakeModel()
    monkeypatch.setattr(inference, "_load", lambda source, device: model)

    te.synthesize("测试句子。" * 80, "chinese", str(ref))
    te.synthesize_one("再读一句", "chinese", str(ref))

    assert len(prompt_calls) == 1
    assert prompt_calls[0] == (str(ref), True)
    assert len(gen_calls) >= 3
    assert all(c.get("voice_clone_prompt") == ["prompt-1"] for c in gen_calls)
    assert all("ref_audio" not in c for c in gen_calls)


def test_voice_clone_prompt_invalidated_on_replace_and_delete(tmp_path, monkeypatch):
    """参考音频被覆盖时重建特征；被删除时不复用旧缓存，交由下游报错。"""
    from collections import OrderedDict

    ref = tmp_path / "voice.wav"
    ref.write_bytes(b"audio-v1")
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)
    monkeypatch.setattr(inference, "_PROMPT_CACHE", OrderedDict())

    prompt_calls = []
    gen_calls = []

    class _FakeModel:
        def create_voice_clone_prompt(self, ref_audio, x_vector_only_mode=False):
            prompt_calls.append(ref_audio)
            return [f"p{len(prompt_calls)}"]

        def generate_voice_clone(self, **kwargs):
            gen_calls.append(kwargs)
            return [np.full(2400, 0.2, dtype=np.float32)], 24000

    model = _FakeModel()
    monkeypatch.setattr(inference, "_load", lambda source, device: model)

    te.synthesize_one("first", "english", str(ref))
    assert gen_calls[-1]["voice_clone_prompt"] == ["p1"]

    # 覆盖原文件（不同长度/内容）→ 必须重新提取
    ref.write_bytes(b"audio-v2-replaced-longer")
    te.synthesize_one("second", "english", str(ref))
    assert len(prompt_calls) == 2
    assert gen_calls[-1]["voice_clone_prompt"] == ["p2"]

    # 删除原文件 → 不可命中旧缓存，应退回直接传 ref_audio 触发缺失报错
    ref.unlink()
    te.synthesize_one("third", "english", str(ref))
    assert len(prompt_calls) == 2
    assert "voice_clone_prompt" not in gen_calls[-1]
    assert gen_calls[-1]["ref_audio"] == str(ref)
    assert gen_calls[-1]["x_vector_only_mode"] is True


def test_voice_clone_prompt_lru_eviction_and_model_isolation(tmp_path, monkeypatch):
    """缓存受上限约束按 LRU 淘汰，且不同模型档位不共享特征。"""
    from collections import OrderedDict

    files = []
    for i in range(3):
        p = tmp_path / f"v{i}.wav"
        p.write_bytes(f"voice-data-{i}".encode())
        files.append(str(p))

    monkeypatch.setattr(inference, "_cuda_available", lambda: True)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: True)
    monkeypatch.setattr(model_store, "ensure_model", lambda mid: mid)
    monkeypatch.setattr(model_store, "resolve_model_dir", lambda mid: mid)
    monkeypatch.setattr(inference, "_PROMPT_CACHE", OrderedDict())
    monkeypatch.setattr(inference, "_PROMPT_CACHE_MAX", 2)

    class _FakeModel:
        def __init__(self, tag):
            self.tag = tag
            self.calls = []

        def create_voice_clone_prompt(self, ref_audio, x_vector_only_mode=False):
            self.calls.append(ref_audio)
            return [(self.tag, ref_audio, len(self.calls))]

        def generate_voice_clone(self, **kwargs):
            return [np.full(2400, 0.2, dtype=np.float32)], 24000

    models = {
        te.config.MODEL_06B: _FakeModel("0.6b"),
        te.config.MODEL_17B: _FakeModel("1.7b"),
    }
    monkeypatch.setattr(inference, "_load", lambda source, device: models[source])

    te.synthesize_one("a", "english", files[0], {"model": "0.6b"})
    te.synthesize_one("b", "english", files[1], {"model": "0.6b"})
    te.synthesize_one("c", "english", files[2], {"model": "0.6b"})   # 淘汰 files[0]
    assert len(inference._PROMPT_CACHE) == 2

    te.synthesize_one("b2", "english", files[1], {"model": "0.6b"})  # 仍命中
    assert len(models[te.config.MODEL_06B].calls) == 3

    te.synthesize_one("a2", "english", files[0], {"model": "0.6b"})  # 已被淘汰，重提
    assert len(models[te.config.MODEL_06B].calls) == 4

    # 切到 1.7B 用同一文件，不得复用 0.6B 的特征
    te.synthesize_one("a-17b", "english", files[0], {"model": "1.7b"})
    assert len(models[te.config.MODEL_17B].calls) == 1


def test_output_naming_helpers_sanitize_and_preserve_cjk():
    assert te.source_stem(r"C:\videos\2026.10.26 第一讲.mp4") == "2026.10.26 第一讲"
    assert te.source_stem("../dir/bad:name?.srt") == "bad:name?"
    assert te.safe_stem(r"..\dir\bad:name?", fallback="easyvoice") == "bad_name"
    assert te.safe_stem("CON", fallback="easyvoice") == "easyvoice"
    assert te.safe_stem("nul.txt", fallback="easyvoice") == "easyvoice"
    assert te.safe_stem("   ...  ", fallback="easyvoice") == "easyvoice"

    assert te.tts_output_stem("大家好，欢迎收看今天的视频教程！", "温柔女声") == "温柔女声_大家好 欢迎收看今天的视频教程"
    assert te.tts_output_stem("Hello, world! Ready?", "") == "Hello world Ready"
    assert te.tts_output_stem("...!!!", "晓晓") == "晓晓"
    assert te.tts_output_stem("...!!!", "") == "easyvoice"
    assert te.tts_output_stem("NUL", "") == "easyvoice"

    assert te.dub_output_stem("2026.10.26 第一讲.srt") == "2026.10.26 第一讲_dub"
    assert te.dub_output_stem("2026.10.26 第一讲") == "2026.10.26 第一讲_dub"
    assert te.dub_output_stem("第一讲_dub") == "第一讲_dub"
    assert te.dub_output_stem("") == "subtitle_dub"


def test_synthesize_names_output_and_dedups_incrementally(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.setattr(te.config, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(inference, "_cuda_available", lambda: False)
    monkeypatch.setattr(model_store, "has_17b_downloaded", lambda: False)
    monkeypatch.setattr(inference, "_raw_synthesize",
                        lambda *a, **k: ([np.full(2400, 0.2, dtype=np.float32)], 24000))

    p1 = Path(te.synthesize("你好，世界！", "chinese", str(tmp_path / "ref.wav"), voice_name="温柔女声"))
    p2 = Path(te.synthesize("你好，世界！", "chinese", str(tmp_path / "ref.wav"), voice_name="温柔女声"))
    assert p1.name == "温柔女声_你好 世界.wav"
    assert p2.name == "温柔女声_你好 世界 (2).wav"
    assert p1.is_file() and p2.is_file()


def test_apply_speed_replaces_in_place_without_leaving_spd_copies(tmp_path, monkeypatch):
    src = tmp_path / "温柔女声_你好.wav"
    src.write_bytes(b"orig")

    def _fake_run(cmd, **kwargs):
        out_path = cmd[-1]
        assert out_path != str(src)
        with open(out_path, "wb") as f:
            f.write(b"sped")
        return type("R", (), {"returncode": 0})()

    monkeypatch.setattr(processing.subprocess, "run", _fake_run)
    res = processing._apply_speed(str(src), 1.25)
    assert res == str(src)
    assert src.read_bytes() == b"sped"
    assert [p.name for p in tmp_path.iterdir()] == ["温柔女声_你好.wav"]


def test_assemble_timeline_uses_source_name_and_keeps_pair_numbers_synced(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.setattr(te.config, "OUTPUTS_DIR", tmp_path)
    items = [{"start": 0.0, "end": 1.0, "text": "第一句", "audio": np.full(2400, 0.2, np.float32)}]

    w1, s1 = te.assemble_timeline(items, source_name="第一讲")
    assert Path(w1).name == "第一讲_dub.wav"
    assert Path(s1).name == "第一讲_dub.srt"

    # 删掉其中一个文件后再次导出，成对查重应一起顺延到 (2)，保证 wav 与 srt 永远同名配对
    Path(s1).unlink()
    w2, s2 = te.assemble_timeline(items, source_name="第一讲")
    assert Path(w2).name == "第一讲_dub (2).wav"
    assert Path(s2).name == "第一讲_dub (2).srt"


def test_decode_subtitle_bytes_auto_detects_common_encodings():
    import codecs

    fr_text = (
        "1\n00:00:12,000 --> 00:00:15,500\n- Bonjour, tu es prêt pour le petit-déjeuner ?\n"
        "- Oui, j’arrive tout de suite !\n\n"
        "2\n00:00:16,000 --> 00:00:20,000\nC’est un été magnifique en Italie, près de Crémone.\n"
        "« Très bien… » — Où sont passés les livres d’archéologie ?\n"
    )
    assert te.decode_subtitle_bytes(fr_text.encode("cp1252")) == fr_text

    zh_text = ("1\n00:00:01,000 --> 00:00:03,000\n你好世界，这是中文字幕编码自动转换测试。\n\n" * 6)
    assert te.decode_subtitle_bytes(zh_text.encode("gb18030")) == zh_text

    big5_text = ("1\n00:00:01,000 --> 00:00:03,000\n繁體中文字幕測試，這是台灣常見的編碼格式。\n\n" * 5)
    assert te.decode_subtitle_bytes(big5_text.encode("big5")) == big5_text

    ja_text = ("1\n00:00:01,000 --> 00:00:03,000\nこんにちは、これは日本語の字幕テストです。\n\n" * 5)
    assert te.decode_subtitle_bytes(ja_text.encode("shift_jis")) == ja_text

    ko_text = ("1\n00:00:01,000 --> 00:00:03,000\n안녕하세요, 이것은 한국어 자막 테스트입니다.\n\n" * 5)
    assert te.decode_subtitle_bytes(ko_text.encode("cp949")) == ko_text

    ru_text = ("1\n00:00:01,000 --> 00:00:03,000\nПривет мир, это тест русских субтитров.\n\n" * 5)
    assert te.decode_subtitle_bytes(ru_text.encode("cp1251")) == ru_text

    # BOM-less UTF-16LE / UTF-16BE (ASCII-heavy and CJK-heavy) & BOM UTF-32
    u16_text = "1\n00:00:01,000 --> 00:00:02,000\n中文配音 Hello\n"
    assert te.decode_subtitle_bytes(u16_text.encode("utf-16-le")) == u16_text
    assert te.decode_subtitle_bytes(u16_text.encode("utf-16-be")) == u16_text
    assert te.decode_subtitle_bytes(codecs.BOM_UTF32_LE + u16_text.encode("utf-32-le")) == u16_text
    cjk_heavy = "1\n00:00:01,000 --> 00:00:02,000\n" + ("这是很长的中文台词用于降低零字节密度测试。" * 20) + "\n"
    assert te.decode_subtitle_bytes(cjk_heavy.encode("utf-16-le")) == cjk_heavy


def test_decode_subtitle_bytes_handles_long_ascii_head_stray_nul_and_rejects_garbage():
    import pytest

    # 600KB > 512KB 采样窗口的纯 ASCII 前缀 + 尾部 GBK，不能因为只采文件头被误判成 ascii
    head = ("Hello world. " * 50000).encode("ascii")
    tail = ("早上好，欢迎使用易声字幕配音。\n" * 6).encode("gbk")
    decoded = te.decode_subtitle_bytes(head + tail)
    assert "早上好，欢迎使用易声字幕配音。" in decoded

    # 合法 UTF-8 中偶发游离 NUL 不应整份拒掉
    stray = b"1\n00:00:01,000 --> 00:00:02,000\nHello\x00 world\n"
    assert te.decode_subtitle_bytes(stray) == "1\n00:00:01,000 --> 00:00:02,000\nHello world\n"

    # 无法可靠判别的极短非 UTF-8 片段与二进制文件必须明确报错，绝不返回 U+FFFD 或乱码
    with pytest.raises(UnicodeError):
        te.decode_subtitle_bytes("你好世界".encode("gbk"))
    with pytest.raises(UnicodeError):
        te.decode_subtitle_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(128, 256)))


def test_parse_subtitles_handles_compact_srt_vtt_meta_tags_and_variants():
    # 紧凑 SRT（cue 间无空行）+ 内联 HTML/ASS 排版标签（保留 I <3 you）
    compact = (
        "1\n00:00:01,000 --> 00:00:02,500\n<i>{\\an8}Bonjour</i> <font color=\"#fff\">monde</font>\n"
        "2\n00:00:03,000 --> 00:00:04,500\nI <3 you and A --> B\n"
    )
    cues = te.parse_subtitles(compact)
    assert len(cues) == 2
    assert cues[0]["text"] == "Bonjour monde"
    assert cues[1]["text"] == "I <3 you and A --> B"

    # WebVTT NOTE/STYLE 块、cue id、内联 <c>/<v>/卡拉OK 时间戳
    vtt = (
        "WEBVTT\n\n"
        "NOTE this comment\nspans two lines\n\n"
        "STYLE\n::cue { color: white; }\n\n"
        "cue-1\n00:01.500 --> 00:03.000 align:start\n<v Alice><c.yellow>Hello</c> <00:02.000>world</v>\n"
    )
    v_cues = te.parse_subtitles(vtt)
    assert len(v_cues) == 1
    assert v_cues[0]["start"] == 1.5 and v_cues[0]["end"] == 3.0
    assert v_cues[0]["text"] == "Hello world"

    # 裸秒与省毫秒变体时间码
    variants = "1\n0.00 --> 2.50\nFirst\n\n2\n00:05 --> 00:08\nSecond\n"
    var_cues = te.parse_subtitles(variants)
    assert [(c["start"], c["end"], c["text"]) for c in var_cues] == [
        (0.0, 2.5, "First"),
        (5.0, 8.0, "Second"),
    ]


def _fake_torch(monkeypatch, *, available=True, ones_err=None, sync_err=None):
    import sys
    from types import SimpleNamespace
    from unittest.mock import Mock

    monkeypatch.delenv("EASYVOICE_FORCE_CPU", raising=False)
    monkeypatch.setattr(inference, "_CUDA_USABLE", None)
    ones_mock = Mock(return_value=SimpleNamespace(add_=Mock()))
    if ones_err is not None:
        ones_mock.side_effect = ones_err
    sync_mock = Mock()
    if sync_err is not None:
        sync_mock.side_effect = sync_err
    fake = SimpleNamespace(
        cuda=SimpleNamespace(is_available=Mock(return_value=available), synchronize=sync_mock),
        ones=ones_mock,
    )
    monkeypatch.setitem(sys.modules, "torch", fake)
    return fake


def test_cuda_probe_caches_compatible_and_incompatible_gpu(monkeypatch):
    import pytest

    # 1) 兼容显卡只探测并同步一次
    fake = _fake_torch(monkeypatch)
    assert inference._cuda_available() is True
    assert inference._cuda_available() is True
    fake.ones.assert_called_once_with(1, device="cuda:0")
    fake.cuda.synchronize.assert_called_once()

    # 2) EASYVOICE_FORCE_CPU=1 立即生效（即便之前已探测成功）
    monkeypatch.setenv("EASYVOICE_FORCE_CPU", "1")
    assert inference._cuda_available() is False
    monkeypatch.delenv("EASYVOICE_FORCE_CPU")

    # 3) 驱动可见但内核不兼容（ones 或 synchronize 抛错）-> 禁用 CUDA 并记住结果
    err = RuntimeError("CUDA error: no kernel image is available for execution on the device")
    fake2 = _fake_torch(monkeypatch, ones_err=err)
    assert inference._cuda_available() is False
    assert inference._cuda_available() is False
    fake2.ones.assert_called_once()

    fake3 = _fake_torch(monkeypatch, sync_err=RuntimeError("invalid device function"))
    assert inference._cuda_available() is False
    fake3.cuda.synchronize.assert_called_once()

    # 4) 其他错误（如显存不足）不吞掉
    _fake_torch(monkeypatch, ones_err=RuntimeError("CUDA out of memory"))
    with pytest.raises(RuntimeError, match="out of memory"):
        inference._cuda_available()


def test_raw_synthesize_falls_back_to_cpu_06b_on_incompatible_cuda(monkeypatch):
    import pytest

    monkeypatch.setattr(inference, "_CUDA_USABLE", True)
    calls = []

    class FakeModel:
        def __init__(self, device):
            self.device = device

        def generate_voice_clone(self, **kw):
            if self.device == "cuda":
                raise RuntimeError("CUDA error: no kernel image is available for execution on the device")
            return [np.zeros(480, dtype=np.float32)], 24000

    def fake_load(source, device):
        calls.append((source, device))
        return FakeModel(device)

    monkeypatch.setattr(inference, "_load", fake_load)
    monkeypatch.setattr(model_store, "resolve_model_dir", lambda mid: f"resolved:{mid}")

    wavs, sr = inference._raw_synthesize("你好", "chinese", "ref.wav", "cuda", "resolved:1.7b")
    assert sr == 24000 and len(wavs) == 1
    assert calls == [("resolved:1.7b", "cuda"), (f"resolved:{te.config.MODEL_06B}", "cpu")]
    assert inference._CUDA_USABLE is False

    # 非内核不兼容错误（如 OOM）仍正常上抛，不静默重试
    class OomModel:
        def generate_voice_clone(self, **kw):
            raise RuntimeError("CUDA out of memory")

    monkeypatch.setattr(inference, "_load", lambda s, d: OomModel())
    with pytest.raises(RuntimeError, match="out of memory"):
        inference._raw_synthesize("你好", "chinese", "ref.wav", "cuda", "resolved:0.6b")





def test_srt_blank_lines_in_edited_cue_preserve_following_text():
    srt = te.cues_to_srt([(0, 1, "第一行\r\n  \r\n第二行"), (2, 1, "尾句")])
    assert "第一行\n第二行" in srt
    assert te.parse_subtitles(srt) == [
        {"start": 0, "end": 1, "text": "第一行 第二行"},
        {"start": 2, "end": 3, "text": "尾句"},
    ]


def test_cached_model_rechecked_after_damage_and_failed_repair(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace
    import pytest

    model = te.config.MODEL_06B
    monkeypatch.setattr(te.config, "MODELS_DIR", tmp_path)
    monkeypatch.setenv("MODELSCOPE_CACHE", str(tmp_path))
    monkeypatch.setattr(model_store, "_DOWNLOADED_DIRS", {})
    target = tmp_path / "download"
    _make_model_dir(target)
    calls = []

    def download(*args, **kwargs):
        calls.append(args)
        return str(target)

    monkeypatch.setitem(sys.modules, "modelscope", SimpleNamespace(snapshot_download=download))
    assert te.ensure_model(model) == str(target)
    tokenizer = target / "speech_tokenizer/model.safetensors"
    tokenizer.write_bytes(b"")
    assert te.resolve_model_dir(model) == model
    with pytest.raises(RuntimeError, match="Incomplete model download"):
        te.ensure_model(model)
    tokenizer.write_bytes(b"repaired")
    assert te.ensure_model(model) == str(target)
    assert len(calls) == 2
