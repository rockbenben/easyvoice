# Changelog

**English** · [简体中文](CHANGELOG.md)

Full notes for each release are on [Releases](../../releases).

## Unreleased

## v1.3.0

### Reading and voices

- Edit text, audition voices, adjust speed and apply presets in one workspace. Press `Ctrl+Enter` to generate speech. The layout adapts to narrow screens and follows the system dark theme.
- Recording or uploading a voice selects it automatically. Preview, rename and reorder voices by dragging or using the keyboard. Changes appear in both reading and dubbing.
- Long passages and subtitle batches reuse voice features. Output names include the voice and a text excerpt. Speed changes keep only the finished audio.

### Subtitle dubbing

- Detect common East Asian and Western subtitle encodings, handle compact SRT and VTT files, and improve large subtitle imports. Ambiguous files prompt you to save as UTF-8.
- Import FunASR Subtitle speaker labels such as `[spk0]` and renamed speakers. Batch generation and individual retakes automatically assemble the audio. Export matching `_dub.wav` and `_dub.srt` files or dub the original video.
- Reload the same tab to restore saved edits, voice assignments, results and export links. Projects expire after a server restart or 24 hours of inactivity. Re-enter unsaved drafts and reselect the source video.

### Upgrading and downloading

- The new FastAPI, React/Vite and Ant Design interface supports Simplified Chinese, Traditional Chinese and English, including built-in controls and connection errors. Portable builds need no Node.js. Existing voices and presets remain available. Reapply browser preferences once after upgrading from Gradio.
- Launching again opens the existing Windows instance. Fixed startup with conflicting Python settings, blocked browser storage and incomplete model caches. Incompatible GPUs fall back to CPU.
- Both packages include SHA-256-verified FFmpeg and ffprobe 9.1 and test subtitle decoding with bundled `chardet 5.2.0`.
- The CPU ZIP downloads the model on first launch. The CUDA build includes the 0.6B model. Put all numbered volumes and the matching `-merge.bat` together and run the script to extract. Launch either edition with `Start EasyVoice.bat`.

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
