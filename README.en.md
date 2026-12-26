# EasyVoice (易声)

> Local offline TTS & voice cloning (Qwen3-TTS) — clone a voice from a short clip, read in 10 languages, or dub multi-speaker subtitles.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE) [![Release](https://img.shields.io/github/v/release/rockbenben/easyvoice)](https://github.com/rockbenben/easyvoice/releases/latest) [![Powered by Qwen3-TTS](https://img.shields.io/badge/Powered%20by-Qwen3--TTS-orange.svg)](https://github.com/QwenLM/Qwen3-TTS) [![365 Open Source Plan #018](https://img.shields.io/badge/365%20Open%20Source%20Plan-%23018-1f6feb)](https://github.com/rockbenben/365opensource)

[⬇ Download Bundle](../../releases/latest) · [🇨🇳 China Mirror](https://alist.newzone.top:9003/apps/EasyVoice) · [简体中文](README.md)

![Read Aloud workspace: enter text or pick a sample on the left; audition voices and tune style, speed, and presets on the right](assets/brand/screenshot.en.png)

Free, offline, and requires no account or API key — unzip and double-click on Windows to launch in your browser. Powered by Qwen3-TTS for 10-language voice cloning, text-to-speech, and multi-speaker subtitle dubbing, running entirely on your machine with automatic CUDA acceleration and CPU fallback.

## Supported

| Dimension | Supported scope & notes |
|---|---|
| **OS** | Windows 10/11 (all-in-one bundle); macOS / Linux (run from source) |
| **Hardware** | NVIDIA GPU (auto CUDA acceleration, 0.6B / 1.7B models); CPU fallback (0.6B model) |
| **Languages** | Chinese, English, Japanese, Korean, German, French, Russian, Portuguese, Spanish, Italian (10 languages, auto-detect by default) |
| **Subtitles** | SRT, VTT, LRC (auto non-UTF-8 encoding detection & speaker-prefix parsing; assign a voice per character) |
| **Reference Audio** | WAV, MP3, and common audio formats via file upload or mic recording (~5–15s of clean single-speaker speech recommended) |
| **Video Muxing** | MP4 output with "Replace original" or "Keep original (ducked)" audio modes |
| **Network** | 100% offline local inference, zero data uploaded. The full bundle ships the 0.6B model and runs without internet; the CPU lite bundle and first use of 1.7B download weights automatically from ModelScope |

## What it does

- **Voice cloning** — Upload or record ~10s of clean speech to clone any voice, with instant `▶` audition and drag-to-reorder (`⠿`) voice management for read-aloud and subtitle dubbing.
- **Multilingual dubbing** — 10 languages (Chinese, English, Japanese, Korean, German, French, Russian, Portuguese, Spanish, Italian) with auto-detection, style/speed presets, and `Ctrl+Enter` (`⌘+Enter` on macOS) quick synthesis.
- **Multi-speaker subtitle dubbing** — Import SRT / VTT / LRC (encoding and speakers detected automatically), assign a voice per character, preview/edit/re-roll lines individually, and auto-assemble synced audio plus aligned subtitles. Only have video? Use [funasr-subtitle](https://github.com/rockbenben/funasr-subtitle) to extract subtitles first. EasyVoice recognizes `[spk0]` and renamed speakers such as `[Jane Doe]` in SRT and VTT exports.
- **Direct video export** — Built-in FFmpeg muxing pipeline outputs a finalized MP4 video with synced dubbing and aligned subtitles.
- **Trilingual UI & saved presets** — Simplified Chinese / Traditional Chinese / English, auto-detected from the browser, with local persistence for voice, speed, style, and custom presets.

## Quick start

### 1. Download

Grab a bundle from **[Releases](../../releases/latest)** (or the **[China Mirror](https://alist.newzone.top:9003/apps/EasyVoice)**):

| Bundle | Size & Model | Best for |
|---|---|---|
| **Full bundle** (GPU / CPU auto) | ~5.4 GB (see Release for volumes); bundled 0.6B model | NVIDIA GPU, fast synthesis, or offline use |
| **CPU lite bundle** | ~0.55 GB (single file); auto-downloads 0.6B model on first launch (~2.3 GB) | No GPU / lightweight download |

- **Full bundle**: Download every part (`easyvoice-vX.Y.Z-cuda-win-x64.zip.001`, `.002`, and so on) and place them next to `easyvoice-vX.Y.Z-cuda-win-x64-merge.bat`. Double-click the bat to merge and extract. If you downloaded a complete ZIP, extract it directly.
- **CPU lite bundle**: Download `easyvoice-vX.Y.Z-cpu-win-x64.zip` and extract.

### 2. Launch

In the extracted folder, double-click **`Start EasyVoice.bat`**. First launch initializes the runtime (~1 min) and then loads the model (~30s); the CPU lite bundle also downloads the 0.6B model first (~2.3 GB).

> [!NOTE]
> To quit the service, close the command prompt window, or click the on-page **Quit** button in the top right corner (closing the browser tab alone does not stop the background process).

### 3. Generate your first clip

A browser tab opens automatically at `http://127.0.0.1:7860` (if the port is taken or reserved by the system, the next available one is used):

1. **Read Aloud**: Type text in the script area (or click **Intro**, **Short clip**, or **Multilingual** to load a sample), click `▶` on a voice card on the right to audition and select a voice, tune style or speed, and click **Generate** (or press `Ctrl+Enter` / `⌘+Enter`) to play and download the WAV;
2. **Voices**: Switch to **Voices** to upload or record ~10s of clean speech, click **Save & Use** to auto-select it, and drag `⠿` handles to reorder or preview, rename, and delete voices;
3. **Subtitle Dub**: Switch to **Subtitle Dub** and drop in an SRT / VTT / LRC file to auto-parse speakers, assign a voice per character, click **Generate all** to play the assembled audio and download aligned subtitles, and optionally mux into your source video as MP4.

### Upgrading an existing install

Each bundle extracts into its own folder. When upgrading, **keep your old directory first**:

1. Quit the running old version;
2. Unzip the new bundle into a new folder;
3. Copy `voices/` (voice library), `presets/` (presets), and `outputs/` (generated results) from the old folder to the same place in the new one. On the CPU lite bundle, copy `models/` as well to skip re-downloading. Verify that the new version works properly before deleting the old folder.

The React interface stores preferences separately from Gradio. Re-select your voice and settings once after upgrading. Saved presets and voice files still work.

## Limitations

- **CPU generation is slow** — CPU inference takes ~20–40s per sentence (minutes for paragraphs); best for testing and short clips. For fast long-form dubbing, an NVIDIA GPU is recommended.
- **Voice clone fidelity depends on reference audio** — Use 5–15 seconds of clean, single-speaker audio without background music or heavy reverb; background noise will degrade output timbre.
- **Long text is automatically chunked** — Passages exceeding 200 characters are automatically split by punctuation and assembled with 0.25s natural pauses. For long scripts, the Subtitle Dub tab is recommended for cue-level timing control.
- **Subtitle edits stay in the current browser session** — Unexported subtitle edits are cleared on page refresh or tab close; finish generating and export before closing the page.

## Running from source

For Linux / macOS usage, secondary development, or custom builds, see **[DEVELOPMENT.en.md](DEVELOPMENT.en.md)**. For system design and architecture decisions, see **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

## Changelog

Per-release notes live on [Releases](../../releases/latest); source changes that are not in a bundle build yet are listed in [CHANGELOG.en.md](CHANGELOG.en.md).

## License & Credits

- EasyVoice code is licensed under the **[MIT License](LICENSE)**.
- Speech synthesis is powered by **[Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS)** (Apache License 2.0).
- Third-party component licenses in all-in-one bundles (including Qwen3-TTS weights, standalone FFmpeg GPLv3 binaries, and the Python runtime) are documented in **[THIRD-PARTY-NOTICES](assets/packaging/THIRD-PARTY-NOTICES.txt)**.

## About the 365 Open Source Plan

Project **#018** of the [365 Open Source Plan](https://github.com/rockbenben/365opensource) — one person + AI, 300+ open-source projects in a year.

[Submit your idea →](https://365.aishort.top/) · [Discord](https://discord.gg/PZTQfJ4GjX) · [Telegram](https://t.me/aishort_top)
