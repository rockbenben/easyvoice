"""Run explicitly after npm build with Playwright Chromium installed."""
import socket
import threading
import time

import numpy as np
import pytest
import soundfile as sf
import uvicorn
from playwright.sync_api import expect, sync_playwright

from app import api, config, seed, tts_engine


@pytest.fixture
def url(tmp_path, monkeypatch):
    for name in ("VOICES_DIR", "PRESETS_DIR", "OUTPUTS_DIR"):
        monkeypatch.setattr(config, name, tmp_path / name)
    config.ensure_dirs()
    seed.seed_defaults()

    def synth(**kwargs):
        path = config.OUTPUTS_DIR / "hello.wav"
        sf.write(path, np.zeros(24000), 24000)
        return str(path)

    monkeypatch.setattr(tts_engine, "synthesize", synth)
    monkeypatch.setattr(tts_engine, "is_gpu", lambda: False)
    monkeypatch.setattr(tts_engine, "synthesize_one", lambda *_: (np.ones(480), 24000))
    assert (api.DIST / "index.html").is_file()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(api.create_app(), access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(5)


def test_production_workflows(url):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=pw.chromium.executable_path)
        page = browser.new_page(locale="en-US")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(8000)
        page.set_default_navigation_timeout(30000)
        page.goto(url)
        expect(page.locator(".panel")).to_contain_text("Deep Male")
        page.get_by_text("繁", exact=True).click()
        expect(page.locator(".panel")).to_contain_text("低沉男聲")
        page.get_by_text("简", exact=True).click()
        page.get_by_text("有声书旁白", exact=True).click()
        page.reload()
        expect(page.locator("output").first).to_have_text("0.95×")
        page.locator(".paper .primary").click()
        expect(page.locator("[role=status]")).to_contain_text("请先输入")
        expect(page.locator(".paper .primary")).to_be_enabled()
        page.locator(".paper textarea").fill("你好")
        page.locator(".paper textarea").press("Control+Enter")
        expect(page.locator(".result audio")).to_be_visible()
        page.get_by_text("字幕配音", exact=True).click()
        file = page.locator(".sub input[type=file]").first
        file.set_input_files({"name": "talk.srt", "mimeType": "text/plain",
                              "buffer": "1\n00:00:00,000 --> 00:00:02,000\n甲：早上好\n".encode()})
        expect(page.locator(".sub")).to_contain_text("已解析")
        page.locator(".role-voice").first.click()
        page.locator(".ant-select-item-option").nth(1).click()
        expect(page.locator(".role-voice").first).to_contain_text("明亮女声")
        page.locator("tbody tr").click()
        page.locator(".sub textarea").fill("改好了")
        page.locator(".sub .primary").click()
        expect(page.locator("[role=status]")).to_contain_text("未保存")
        page.get_by_text("保存并重录", exact=True).click()
        expect(page.locator("tbody")).to_contain_text("完成")
        expect(page.locator(".sub .result")).to_contain_text("SRT")
        page.get_by_text("繁", exact=True).click()
        page.reload()
        expect(page.locator("html")).to_have_attribute("lang", "zh-Hant")
        page.get_by_text("简", exact=True).click()
        expect(page.locator("tbody")).to_contain_text("改好了")
        expect(page.locator("tbody")).to_contain_text("完成")
        expect(page.locator(".sub .result")).to_contain_text("SRT")
        page.route("**/project", lambda route: route.abort(), times=1)
        page.reload()
        expect(page.locator("[role=status]")).to_contain_text("连接失败")
        expect(file).to_be_enabled()
        page.reload()
        expect(page.locator("tbody")).to_contain_text("改好了")
        file.set_input_files({"name": "dialogue.vtt", "mimeType": "text/vtt",
                              "buffer": "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n[Jane Doe] Hello!\n".encode()})
        expect(page.locator("tbody td").nth(2)).to_have_text("Jane Doe")
        expect(page.locator("tbody td").nth(3)).to_have_text("Hello!")
        page.locator("tbody tr").click()
        page.locator(".sub textarea").fill("   ")
        page.get_by_text("保存并重录", exact=True).click()
        expect(page.locator("[role=status]")).to_contain_text("字幕内容不能为空")
        expect(page.locator("tbody td").nth(3)).to_have_text("Hello!")
        page.locator(".sub input[type=checkbox]").uncheck()
        expect(page.locator("tbody td").nth(3)).to_have_text("[Jane Doe] Hello!")
        page.reload()
        expect(page.locator("tbody td").nth(3)).to_have_text("[Jane Doe] Hello!")
        page.locator(".sub input[type=checkbox]").check()
        expect(page.locator("tbody td").nth(2)).to_have_text("Jane Doe")
        page.locator(".sub button.link").first.click()
        expect(page.locator("tbody")).to_have_count(0)
        page.reload()
        expect(file).to_be_enabled()
        expect(page.locator("tbody")).to_have_count(0)
        page.get_by_text("音色库", exact=True).click()
        page.locator(".manager").first.get_by_text("改名").click()
        page.locator(".manager input").fill("旁白")
        page.get_by_text("✓ 保存", exact=True).click()
        expect(page.locator(".manager").first).to_contain_text("旁白")
        page.set_viewport_size({"width": 390, "height": 840})
        for tab in ("朗读", "字幕配音", "音色库"):
            page.locator("nav").get_by_text(tab, exact=True).click()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors
        browser.close()


def test_reload_during_generation_can_stop_and_resume(url, monkeypatch):
    started, release = threading.Event(), threading.Event()
    calls = []

    def synth(text, *_):
        calls.append(text)
        started.set()
        assert release.wait(20)
        return np.ones(480), 24000

    monkeypatch.setattr(tts_engine, "synthesize_one", synth)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=pw.chromium.executable_path)
        page = browser.new_page(locale="zh-CN")
        page.goto(url)
        page.get_by_text("字幕配音", exact=True).click()
        page.locator(".sub input[type=file]").first.set_input_files({
            "name": "talk.srt", "mimeType": "text/plain",
            "buffer": b"1\n00:00:00,000 --> 00:00:01,000\nOne\n\n2\n00:00:01,000 --> 00:00:02,000\nTwo\n",
        })
        try:
            page.locator(".sub .primary").click()
            assert started.wait(5)
            page.reload()
            with page.expect_response("**/stop") as stopped:
                page.locator("button.stop").click(timeout=8000)
            assert stopped.value.ok
        finally:
            release.set()
        expect(page.locator("tbody tr").first).to_contain_text("完成")
        assert calls == ["One"]
        page.locator(".sub .primary").click()
        expect(page.locator("tbody tr").last).to_contain_text("完成")
        assert calls == ["One", "Two"]
        browser.close()


def test_existing_reader_preferences_and_keyboard_controls(url):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=pw.chromium.executable_path)
        page = browser.new_page(locale="en-US", viewport={"width": 390, "height": 844})
        page.goto(url)
        expect(page.locator(".paper")).to_be_visible()
        # Settings shape persisted by the previous React reader.
        page.evaluate("""() => {
            localStorage.setItem('ev.locale', 'zh-Hans');
            localStorage.setItem('ev.settings', JSON.stringify({
                speed: 1.25, temperature: 0.5, top_p: 0.85, lang: 'english', seed: 27
            }));
        }""")
        page.reload()
        expect(page.locator("output").first).to_have_text("1.25×")
        expect(page.locator(".panel .ant-segmented-item-selected").first).to_have_text("稳定")
        page.locator(".panel [role=slider]").first.press("ArrowRight")
        expect(page.locator("output").first).to_have_text("1.3×")
        page.locator(".panel summary").click()
        expect(page.locator(".ant-input-number-input").first).to_have_value("27")
        page.locator(".panel .ant-segmented").first.get_by_text("生动").click()
        page.reload()
        expect(page.locator("output").first).to_have_text("1.3×")
        expect(page.locator(".panel .ant-segmented-item-selected").first).to_have_text("生动")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()


def test_storage_blocked(url):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=pw.chromium.executable_path)
        page = browser.new_page(locale="zh-TW")
        page.add_init_script("""
          Object.defineProperty(window, "localStorage", {
            get() { throw new DOMException("Blocked", "SecurityError"); }
          });
        """)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        expect(page.locator("html")).to_have_attribute("lang", "zh-Hant")
        page.get_by_text("EN", exact=True).click(timeout=5000)
        expect(page.locator("html")).to_have_attribute("lang", "en")
        expect(page.locator(".panel")).to_be_visible()
        assert not errors
        page.route("**/api/init", lambda route: route.abort())
        page.reload()
        expect(page.locator(".closed-view")).to_contain_text("連線失敗")
        browser.close()
