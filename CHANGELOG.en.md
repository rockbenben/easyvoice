# Changelog

**English** · [简体中文](CHANGELOG.md)

Full notes for each release are on [Releases](../../releases).

## Unreleased

- Fixed portable runtime initialization when the host has conflicting Python environment variables.

- EasyVoice now starts and lets you switch languages and adjust reading settings when browser storage is blocked. Connection errors follow the interface language.

- Built-in Ant Design controls and messages now follow the selected interface language.

- Modernized the web UI and accessibility: added system-synced dark mode, top-layer keyboard-dismissible status toasts, pointer and keyboard drag-and-drop voice reordering, container-responsive stacked subtitle tables on narrow screens, keyboard/touch-accessible parameter hints, smooth `<details>` expansion, semantic landmarks, form Enter submission, focus rings, and Forced Colors Mode support.
- Rebuilt the reader, subtitle editor and voice library with Ant Design. Scripts and presets sit together, with voice previews and playback settings alongside them on wide screens.
- Switching interface languages before reloading now preserves the subtitle project. Bundle checks verify the subtitle encoding detector and decoding results.

- Reloading the same tab restores the subtitle project, saved edits, voice assignments, generated audio and export links. Projects expire after 24 hours of inactivity or a server restart. Unsaved drafts and the selected video are not restored.
- Missing or empty model files no longer count as a complete download.

### Changed

- Recognize `[spk0]` and renamed speakers in SRT and VTT from funasr-subtitle. Empty edits are rejected, and blank lines no longer truncate dialogue in exported SRT.

- Migrated the local interface to FastAPI and React with TypeScript and Vite. The Windows bundle still opens with a double-click and requires no Node.js installation. Existing voices and presets carry over. Browser preferences need to be set once after upgrading from Gradio.
- Read Aloud fits above the fold with a balanced left script stage (one-click starter phrases, `Ctrl+Enter` generation shortcut, in-place language dropdown, live char/duration bar, and progressive audio player) and a right tactile console showing voice cards with instant `▶` audition, style, speed, GPU quality tier, and preset chips with inline save/delete directly — keeping only low-frequency sampling parameters inside the collapsed "Advanced parameters" drawer.
- Voices provides side-by-side voice cloning (auto-selecting newly saved voices), drag-and-drop reordering via the `⠿` handle with atomic persistence, and instant zero-latency `▶` row audition matching Read Aloud (no bulky waveform expansion), along with refined upload layout, clean inline rename styling, and synced updates to Read Aloud voice cards and Subtitle Dub speaker selectors.
- Subtitle Dub auto-parses uploaded files while keeping the file bar pinned at the top with its filename and native `×` clear-to-reset control, expanding language, quality, and speaker-prefix settings directly below (removing the duplicate voice dropdown and preserving speaker assignments on language changes); "Generate all" and single-line "Save & Re-roll" automatically assemble and display the playable full WAV and aligned SRT right away alongside an open video-mux panel.
- Auto-detect and decode non-UTF-8 subtitle encodings on import (Windows-1252 / ISO-8859-1, GBK / GB18030, Big5, Shift_JIS, CP949, Windows-1251, BOM-less UTF-16, UTF-32 with BOM, plus long ASCII heads and stray NULs) and hardened SRT/VTT parsing (compact SRT without blank lines, VTT `NOTE`/`STYLE` blocks, inline formatting tag stripping, bare-second and no-ms timecodes), while still rejecting unrecognizable/binary files clearly instead of silently outputting mojibake.
- Large subtitle projects use a scrollable table. Low-confidence MacRoman guesses for ambiguous GBK subtitles now prompt conversion to UTF-8.
- Kept GitHub and all More apps footer links visible with quieter, low-contrast styling.
- Cached Qwen3-TTS voice-clone prompts via `create_voice_clone_prompt` (LRU keyed by model and reference file metadata) to avoid re-extracting speaker features across long-text chunks and subtitle batches.
- Improved output file naming and layout: Read Aloud writes `<voice>_<text_excerpt>.wav` (speed adjustment replaces in place without leaving `_spd` or duplicate copies), Subtitle Dub derives paired `<subtitle>_dub.wav`/`.srt`, video muxing derives `<video>_dub.mp4`, duplicates increment cleanly with ` (2)`, and per-cue caches live under `outputs/_cache/<project_id>/cue_001.wav`.
- Standardized Windows bundle and GitHub Actions release asset filenames to `easyvoice-<version>-cpu-win-x64.zip`, 3-digit split volumes `easyvoice-<version>-cuda-win-x64.zip.001` with prefix-matched `easyvoice-<version>-cuda-win-x64-merge.bat`, and `SHA256SUMS-cpu.txt` / `SHA256SUMS-cuda.txt`.
- Added a Windows single-instance named mutex and running-tab reuse so double-clicking the launcher again opens the already-running page instead of loading a duplicate multi-GB model; added `EASYVOICE_PORT` override for the preferred listen port.
- Hardened CUDA detection with a one-time tiny-tensor kernel probe + `synchronize()`, automatic fallback to CPU (0.6B) on `no kernel image` / `invalid device function` errors at probe or inference time, and `EASYVOICE_FORCE_CPU=1` for troubleshooting.

## v1.2.0

This update is for anyone who dubs text, edits subtitles one line at a time, or works offline. Download instructions for both Windows bundles are below.

### Changed

- Text dubbing puts the text box, Generate button, and preview on the left, with settings on the right. The columns stack in narrow windows. EasyVoice restores your last language, voice, style, speed, model, and manually adjusted sampling settings after a restart.
- The CPU lite bundle downloads the 0.6B model on first launch. The full bundle includes the model and supports NVIDIA acceleration with CPU fallback. To unpack the full bundle, put every volume next to the merge script and run it. Both bundles include SHA-256 checksum files.

### Fixed

- Subtitle import handles UTF-16, UTF-8 with a BOM, and LRC with multiple or millisecond timestamps. Select a row before editing. Reimporting clears previews and exports from the previous project, and saving an untouched line avoids regenerating it. If a re-recording fails, EasyVoice shows the reason and clears the stale audio preview.
- The interface loads offline with version checks and telemetry disabled. After a restart, EasyVoice uses the local ModelScope model cache. Source installs select interface dependencies compatible with Qwen3-TTS.
- With a fixed seed, splitting long text and running other jobs no longer disturb the result. Keeping the original audio uses the first track and preserves the full picture if that track ends early. Videos with no original track export with the dub alone.

[See Windows download and startup instructions](https://github.com/rockbenben/easyvoice/blob/v1.2.0/README.en.md#quick-start)
