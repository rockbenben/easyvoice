# 开发者文档 · 易声 EasyVoice

[English](DEVELOPMENT.en.md) · **简体中文**

普通用户不需要看这里 —— 下载整合包双击即用，见 [README](README.md)。架构与模块设计见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 开发者运行（本地源码）

### 环境要求

- **Node.js 24 LTS** + npm
- **Python 3.12**（示例使用 conda 环境 `easyvoice`）

### 安装步骤

1. **安装依赖**

   ```bash
   pip install -r requirements.txt
   npm --prefix frontend ci
   npm --prefix frontend run build
   ```

2. **安装 PyTorch CUDA 版**（若有 GPU）

   ```bash
   pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
   ```

   （若无 GPU，跳过此步，CPU 版会在第一步自动安装）

3. **录音和上传音色转码、变速与视频合成需要 FFmpeg**：将 `ffmpeg.exe`（及 `ffprobe.exe`）放到 PATH 或项目 `ffmpeg/` 目录；缺失时语速≠1.0 与视频合成会自动优雅降级（降级为原速音频或仅输出音频+字幕）。

4. **模型**：首次运行自动从 ModelScope 下载到 `models/`（`MODELSCOPE_CACHE` 默认指向该目录，SDK 缓存落在其下的 `models/`，即默认为 `models/models/`）。可设 `MODELSCOPE_CACHE` 自定义缓存根路径。

### 运行应用

```bash
python app_main.py
```

FastAPI 提供 `frontend/dist` 里的生产页面。开发时另开终端运行 `npm --prefix frontend run dev`，Vite 默认将 `/api` 转发到 7860 端口。如果后端使用备用端口，请同步修改 `frontend/vite.config.ts`。修改界面后重新构建即可更新生产页面。`build.ps1` 自动安装前端依赖并构建，整合包用户无需安装 Node.js。

浏览器自动打开 `http://127.0.0.1:7860`。若 7860 被占用、或落在 Windows 系统保留端口段，会自动改用备用端口（7861 / 8600 / 9000 / 5000），以控制台打印的地址为准。

### 运行测试

```bash
python -m pytest -q
```

构建前端后可运行浏览器冒烟测试

```bash
pip install playwright
python -m playwright install chromium
python -m pytest -q tests/browser_smoke.py
```

全量回归测试应全部通过。

---

## 项目结构

```text
easyvoice/
├── app/                  # 应用核心模块
│   ├── config.py         # 全局配置（路径、模型名、支持语言）
│   ├── i18n.py & i18n/   # 界面多语言（简体 / 繁体 / English）
│   ├── voice_library.py  # 音色库管理（增删改查、调序）
│   ├── presets.py        # 预设管理（保存 / 加载参数组合）
│   ├── seed.py           # 首次启动的示例音色 / 预设
│   ├── tts_engine.py     # 合成流程编排
│   ├── engine/           # 模型选择、推理和音频处理
│   ├── subtitle/         # 字幕解析与格式化
│   ├── dubbing_project.py# 字幕配音工程态（说话人识别 / 逐条生成·重录·可中止 / 拼装）
│   ├── video_mux.py      # 把配音合进视频（ffmpeg）
│   ├── routes/           # FastAPI routers
│   ├── schemas.py        # Pydantic
│   ├── sessions.py       # 页面状态与停止信号
│   └── api.py            # FastAPI
├── frontend/             # React + TypeScript + Vite
├── AGENTS.md             # 开发约定正本（改代码前先读）
├── app_main.py           # 应用入口
├── build.ps1             # 整合包打包脚本（conda-pack 运行时 + 模型 + FFmpeg 工具）
├── Start EasyVoice.bat   # Windows 用户启动脚本
├── requirements.txt      # Python 依赖
├── pyproject.toml        # pytest 配置
├── assets/               # 品牌图（brand/）与打包用的第三方声明（packaging/）
├── docs/                 # 架构与设计文档（ARCHITECTURE.md、SPIKE-qwen-tts.md）
└── tests/                # 自动化测试
```

> `models/`、`voices/`、`presets/`、`outputs/`、`ffmpeg/`、`dist/` 为运行时 / 打包产物，已在 `.gitignore` 中忽略。

---

## 整合包打包（可选）

用 `build.ps1` 把已验证的 conda 环境打成「解压双击即用」的整合包：

打包前，在对应环境中用 `python -s -m pip install --no-user -r requirements.txt` 补齐依赖。构建会用 `-E -s` 检查源环境和解包后的运行时（忽略外部 Python 环境变量与用户级包目录）。

```powershell
pwsh -File build.ps1 -Version v1.3.0                  # 完整大包：GPU/CPU 自适应、内置模型（约 5 GiB）
pwsh -File build.ps1 -Version v1.3.0 -Variant cpu     # CPU 精简包：无 CUDA、不含模型（约 0.5GB；模型首启在工具内下载）
```

> ⚠️ **`-Version` 每次发版都要显式传**：默认值写死在 `build.ps1` 的 param 块里，不跟着 Release 走。漏传会产出与上一版同名的目录和 zip，直接覆盖 `dist/` 里的上一版产物，并发出版本号标错的分发包。
>
> 其余参数（`-EnvName` / `-CondaRoot` / `-ModelId` / `-Variant`）见 `build.ps1` 头部注释，通常不用改。

本地打包产物为 `dist/easyvoice-<Version>-cuda-win-x64/`（或 `-cpu-win-x64/`）目录与同名 `.zip`。

## GitHub Actions 发版

在两份 CHANGELOG 中用同一个 `## vX.Y.Z` 标题归档本次更新，再推送指向该提交的同名标签。**Package Windows** 会构建 CPU 精简包和 CUDA 完整版并发布 GitHub Release，正文取自两份 CHANGELOG 的对应版本。CI 使用自带的 `GITHUB_TOKEN`。

CI 在 Windows 上用 Python 3.12 和对应的 PyTorch CPU / CUDA 12.8 构建运行时。打包后，CI 把 ZIP 解压到新目录，重定位运行时并实际生成、解码一段 WAV。CPU 包验证首次下载 0.6B 模型及新进程复用缓存，完整版验证包内模型和无 GPU 时的 CPU 回退。超出单文件限制的完整版自动拆成 `.zip.001`、`.zip.002` 等分卷，并生成同前缀的 `easyvoice-<Version>-cuda-win-x64-merge.bat`。两种包的资产和 SHA-256（`SHA256SUMS-cpu.txt` / `SHA256SUMS-cuda.txt`）均通过核对后，CI 才会公开 Release 草稿。

在 Actions → **Package Windows** → **Run workflow** 中留空 `release_tag`，可选 `cpu`、`gpu` 或 `both` 构建测试包，产物保留 7 天。填写已有的 `release_tag` 并选择 `both` 可重试发布。仅 Release 作业失败时，可在原运行中重跑失败作业，复用已验证的产物。
