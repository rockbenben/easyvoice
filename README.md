# 易声 (EasyVoice)

> 基于 Qwen3-TTS 的本地离线配音与声音克隆工具：录一段人声即可朗读 10 种语言，支持多角色字幕配音与视频合成

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE) [![Release](https://img.shields.io/github/v/release/rockbenben/easyvoice)](https://github.com/rockbenben/easyvoice/releases/latest) [![Powered by Qwen3-TTS](https://img.shields.io/badge/Powered%20by-Qwen3--TTS-orange.svg)](https://github.com/QwenLM/Qwen3-TTS) [![365 开源计划 #018](https://img.shields.io/badge/365%20%E5%BC%80%E6%BA%90%E8%AE%A1%E5%88%92-%23018-1f6feb)](https://github.com/rockbenben/365opensource)

[⬇ 下载整合包](../../releases/latest) · [🇨🇳 国内高速下载](https://alist.newzone.top:9003/apps/EasyVoice) · [English](README.en.md)

![朗读工作台实拍：左侧输入文稿或点示例词条，右侧试听并选用音色、调节风格与语速](assets/brand/screenshot.png)

完全免费、无需注册或配置 API Key，Windows 解压双击即可在浏览器本地运行。基于 Qwen3-TTS 实现 10 种语言的声音克隆、长文朗读与多角色字幕配音，全程本地推理、不传云端，有 NVIDIA 显卡自动开启 CUDA 加速，无显卡自动降级 CPU。

## 支持范围

| 维度 | 支持范围与说明 |
|---|---|
| **系统** | Windows 10/11（解压即用整合包）；macOS / Linux（通过源码运行） |
| **硬件** | NVIDIA 独立显卡（自动启用 CUDA 加速，可选 0.6B / 1.7B 模型）；无显卡自动降级 CPU（固定 0.6B） |
| **语种** | 中文、英语、日语、韩语、德语、法语、俄语、葡萄牙语、西班牙语、意大利语（共 10 种，默认自动识别） |
| **字幕** | SRT、VTT、LRC（自动识别常见非 UTF-8 编码与说话人前缀，按角色分别指定音色） |
| **参考音频** | WAV、MP3 等常见音频格式，支持上传或麦克风录制（建议 5–15 秒清晰单人干声，无背景杂音） |
| **视频合成** | 封装导出 MP4（支持「替换原声」与「保留原声（压低）」两种混音模式） |
| **网络** | 全程本地离线推理，不上传任何音频与文本；完整大包内置 0.6B 模型可断网运行，CPU 精简包首次启动与首次使用 1.7B 时自动从 ModelScope 下载模型 |

## 能做什么

- **声音克隆** —— 上传或录制约 10 秒清晰人声即可克隆目标音色，支持 `▶` 零延迟试听与拖拽 `⠿` 排序，用于任意文本朗读与字幕配音。
- **多语种配音** —— 覆盖中、英、日、韩、德、法、俄、葡、西、意 10 种语言，支持自动语种识别、风格/语速/常用方案切换及 `Ctrl+Enter`（macOS 为 `⌘+Enter`）快捷生成。
- **多角色字幕配音** —— 导入 SRT / VTT / LRC 字幕，自动识别编码与说话人并按角色分配音色，支持逐句试听、改词、重录，自动拼装成品音频并导出对齐时间轴的新字幕。手头只有视频时，可搭配 [funasr-subtitle](https://github.com/rockbenben/funasr-subtitle) 先行转录。导出的 SRT / VTT 中的 `[spk0]`、`[主持人]` 等角色可直接分配音色。
- **一键成片合成** —— 内置 FFmpeg 音视频合成管道，直接输出配音对齐的 MP4 成片与调准后的字幕文件。
- **界面三语与参数记忆** —— 简体 / 繁體 / English 随浏览器语言自动切换，本地持久化保存常用音色、语速、风格与自定义方案。

## 快速开始

### 1. 下载整合包

前往 **[Releases](../../releases/latest)**（国内推荐 **[高速镜像](https://alist.newzone.top:9003/apps/EasyVoice)**）下载对应版本：

| 版本 | 体积与模型 | 适用设备 |
|---|---|---|
| **完整大包**（GPU / CPU 自适应） | ~5.4 GB（分卷数见 Release）；内置 0.6B 模型，解压即用 | NVIDIA 显卡 / 追求快速生成或离线运行 |
| **CPU 精简包** | ~0.55 GB（单文件）；首启自动下载 0.6B 模型（~2.3 GB） | 无独立显卡 / 轻量下载试用 |

- **完整大包**：下载 Release 中的全部分卷（`easyvoice-vX.Y.Z-cuda-win-x64.zip.001`、`.002` 等），与同前缀的 `easyvoice-vX.Y.Z-cuda-win-x64-merge.bat` 放在同一目录，双击 bat 合并解压；如已下载完整 ZIP，直接解压即可。
- **CPU 精简包**：下载 `easyvoice-vX.Y.Z-cpu-win-x64.zip`，直接解压即可。

### 2. 双击启动

进入解压目录，双击运行 **`Start EasyVoice.bat`**。首次启动会先初始化运行时（约 1 分钟）再加载模型（约 30 秒）；CPU 精简包还需先下载 0.6B 模型（约 2.3 GB）。

> [!NOTE]
> 退出服务请关闭弹出的命令行窗口，或在网页右上角点击「退出」按钮（仅关闭浏览器标签页服务仍会在后台常驻）。

### 3. 浏览器使用

服务启动后会自动打开 `http://127.0.0.1:7860`（端口被占用或被系统保留时自动顺延备用端口）：

1. **朗读**：在左侧文稿区输入文字（或点击右上角「示例：介绍」「示例：短视频」「示例：英文」快速填入），在右侧音色卡点 `▶` 试听并选中音色、调节风格与语速，点击「生成语音」（或按 `Ctrl+Enter`）即可播放并下载 WAV；
2. **音色库**：切换到「音色库」上传或录制约 10 秒清晰人声，点击「保存并使用」后自动选中，可拖动 `⠿` 调整顺序、试听、改名或删除；
3. **字幕配音**：切换到「字幕配音」拖入字幕文件自动解析，为各角色指定音色并点击「生成全部」，完成后可直接播放整段配音、下载对齐字幕，也可按需合进原视频导出 MP4。

### 升级已有版本

整合包解压即用，升级时**先保留旧版本目录**：

1. 关掉正在运行的旧版本服务；
2. 将新版本解压到独立新目录；
3. 将旧目录中的 `voices/`（音色库）、`presets/`（预设方案）、`outputs/`（生成记录）完整复制到新目录对应位置；CPU 精简包可一并复制 `models/` 省去重新下载。确认新版本正常运行后再删除旧目录。

新版界面单独保存浏览器偏好。从 Gradio 版升级后，首次使用请重新选择音色和参数，原有音色文件及已保存方案仍可使用。

## 限制与注意事项

- **CPU 模式生成速度较慢** —— CPU 推理约 20–40 秒朗读一句短句，长文本需数分钟，适合短句制作与效果预览；批量或长视频配音推荐使用带 NVIDIA 显卡的完整大包。
- **参考音频质量直接影响克隆效果** —— 建议使用 5–15 秒、无背景音乐、无混响、单人清晰发音的干声音频；嘈杂杂音或背景重叠会被一并拟合。
- **单条长文本自动切块** —— 超过 200 字的长段落会自动按标点分段合成后拼接（段间留 0.25 秒停顿），极长文本建议通过字幕配音模块分句精细控制。
- **字幕编辑仅保存在当前页面** —— 字幕配音页的修改不会跨刷新持久化，刷新或关闭页面前请先完成生成并导出音频或成片。

## 从源码运行

如需在 Linux / macOS 运行、二次开发或自行打包，请查阅 **[DEVELOPMENT.md](DEVELOPMENT.md)**。架构设计与决策依据参见 **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**。

## 更新记录

各版本改动见 [Releases](../../releases/latest)；源码中尚未打进整合包的改动见 [CHANGELOG.md](CHANGELOG.md)。

## 许可证与致谢

- 本项目代码遵循 **[MIT License](LICENSE)**。
- 语音合成基于 **[Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS)**（模型权重遵循 Apache License 2.0）。
- 整合包内附带的第三方组件（含 Qwen3-TTS 权重、独立调用的 FFmpeg GPLv3 工具与 Python 运行时）许可与来源声明见 **[THIRD-PARTY-NOTICES](assets/packaging/THIRD-PARTY-NOTICES.txt)**。

## 关于 365 开源计划

[365 开源计划](https://github.com/rockbenben/365opensource) 的第 **#018** 个项目——一个人 + AI，一年 300+ 个开源项目。

[提交你的需求 →](https://365.aishort.top/) · [Discord](https://discord.gg/PZTQfJ4GjX) · [Telegram](https://t.me/aishort_top)
