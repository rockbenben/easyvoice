# 易声 (EasyVoice) 架构与设计

> 面向维护者的系统总览：模块职责、两条主数据流、以及关键设计决策的**为什么**。
> qwen-tts 库的真实 API 见 [SPIKE-qwen-tts.md](SPIKE-qwen-tts.md)（冻结的调研记录）。

## 1. 总览

本地 FastAPI 服务提供 React 页面，Qwen3-TTS 在本机推理。

- **入口** `app_main.py::main()` 创建目录，配置 FFmpeg，确保 0.6B 模型在位，播种示例数据并在后台预热模型。Uvicorn 使用已经绑定的本地套接字启动服务。
- **三个模式标签页**（`frontend/src`）：朗读（声学工作台：左稿纸与成品播放器 + 右可试听音色卡与风格/语速/方案控制台） · 字幕配音（三阶段渐进工作台） · 音色库（克隆 + 拖拽排序管理）。
- **数据落盘**：`voices/`（音色库 + `index.json`）、`presets/`（每方案一个 JSON）、`outputs/`（生成结果）、`models/`（权重）；均在 `.gitignore` 里。

## 2. 模块职责

| 模块 | 职责 |
|---|---|
| `config.py` | 路径常量、`MODEL_06B/17B`、`SUPPORTED_LANGS`（10 种） |
| `tts_engine.py` | 编排分段合成和字幕配音，保留原有调用入口 |
| `engine/` | `models` 解析模型档位，`inference` 负责推理锁、缓存和随机状态，`audio` 处理音频和时间轴 |
| `subtitle/`、`output_files.py` | 字幕解析与格式化、输出文件路径管理 |
| `dubbing_project.py` | 字幕配音工程态：说话人识别、逐条生成（可中止）/重录、cue 状态机、拼装 |
| `voice_library.py` | 音色库 CRUD + 排序（`index.json`） |
| `presets.py` | 方案保存/读取（文件名安全化 + 冲突校验） |
| `seed.py` | 首启空库时播种示例音色/预设（幂等） |
| `video_mux.py` | 用 ffmpeg 把配音合进视频（替换/保留原声） |
| `i18n.py` + `i18n/*.json` | 简体/繁体/English 三语 |
| `api.py` | 创建 FastAPI 应用并注册路由和异常处理 |
| `routes/`、`schemas.py` | 按通用操作、语音、音色和字幕拆分 HTTP 接口，集中定义请求体 |
| `sessions.py` | 每个应用独立管理页面工程、写锁、进度和停止信号 |
| `frontend/src/` | 朗读、字幕、音色库、设置持久化与语言切换 |

## 3. 主数据流

### 3a. 配音（文本 → 语音）
`POST /api/{key}/speech` → `tts_engine.synthesize`：归一文本（繁→简，仅中文）→ 解析模型档位 → 超 200 字按句/逗号/字数切块 → 逐块 `generate_voice_clone`（x-vector 克隆模式，通过 `create_voice_clone_prompt` 按模型与参考音频 `mtime_ns`/`size` 做 LRU 缓存复用）→ 去首尾异常静音 → 多块间插 0.25s 停顿拼接 → 写 WAV → 变速≠1.0 时 `ffmpeg atempo`（缺 ffmpeg 优雅降级为原速）。

两个合成入口——整段配音的 `synthesize` 与字幕逐条的 `synthesize_one`——共用两段公共实现，避免两份会各自漂移的参数拼装：`_prep_generation`（档位解析 + 1.7B 懒下载 + 种子，见 4.2）和 `_raw_synthesize`（音色特征缓存 + 推理 kwargs + `_INFER_LOCK` 的唯一副本，见 4.1）。

### 3b. 字幕配音（字幕 → 多说话人配音 → 视频）
1. **解析**（`build_project`）：`parse_subtitles_ex` 解析 SRT/VTT/LRC（去 BOM、丢弃起点 >6h 的异常时间戳）→ 按行首「名字：」或「[名字] 」前缀识别说话人 → 建 cue 列表，每 cue 状态 `pending`。
2. **配角**：每个说话人一个音色下拉，改音色把该角色所有 cue 标 `dirty`。
3. **编辑**：单句可仅保存或保存并重录。未保存的文本或角色改动会阻止批量生成与导出。
4. **生成全部**（`generate_all_iter`）：只重生 `pending/dirty/error` 的 cue（`ok` 跳过省时，`error` 重试），逐条 `yield` 供 UI 刷进度与状态表；`cancel_check` 在每条开始前读「停止生成」的取消标记，在条间停下、已完成的保留。同步版 `generate_all` 只是把迭代器消费掉，供不需要逐条反馈的调用方（含测试）使用。
5. **导出**（`assemble` → `assemble_timeline`）：只取 `ok` 的 cue，按 `start` 放上时间轴，超时隙则限速压缩（≤1.5×）贴轴，重叠则后者覆盖；导出反映实际时长的对齐 SRT；有视频则 `video_mux.mux` 合成成片。

**cue 状态机**：`pending →(生成)→ ok/error`；改词/换音色/改角色 →`dirty`；`generate_all_iter` 重生 `pending/dirty/error`；`assemble` 只用 `ok`（跳过的条数在导出区 明示，避免静默缺字）。

## 4. 关键设计决策（为什么）

### 4.1 并发串行——两层锁，职责不重叠
新页面生成独立 UUID，仅刷新时复用当前浏览器历史条目中的 UUID。`GET /api/{key}/project` 恢复服务内存中的工程，生成中遇到写锁时继续轮询，允许用户停止生成。移除字幕时用 `DELETE` 清空工程。浏览器历史只保存页面标识和标签名，未保存的编辑、视频选择和服务重启前的工程不恢复。`writing` 使用非阻塞锁保护该页面的工程，拒绝重叠写入。闲置 24 小时的工程在后续请求时回收。
同步推理在工作线程中执行。生成期间浏览器轮询进度，停止请求在事件循环中设置独立的 `threading.Event`，每条字幕开始前检查取消标记。

- **推理和冷加载串行**：配音与字幕可同时调度，模型冷加载和前向共用 `_INFER_LOCK`，防止并发操作扰动默认随机状态。模型缓存仍在锁内双检，预热线程与首个请求不会重复加载。前向完成后按段释放锁。
- **固定种子按请求隔离**：每次前向在锁内恢复该请求自己的 Torch CPU 和所用 CUDA 设备的随机状态，采样后保存进度供下一段使用，并恢复进程原有状态。`seed=0` 沿用进程随机序列。

### 4.2 模型档位
`resolve_model_pref(pref)` 是设备/默认档的**唯一策略源**：CPU 恒 0.6B（忽略 pref）；GPU 下 `auto`=有 1.7B 就用否则 0.6B，`0.6b`/`1.7b` 照选。它只做判断、不下载。

下载放在两入口共用的 `_prep_generation` 里，且**只对 1.7B 触发**（`ensure_model` 幂等，已在本地即直接返回）：0.6B 是常驻基座，`app_main.main()` 启动时已 `ensure_model`，引擎路径便不必再碰它——这条边界是测试/CI 不产生模型下载的原因，改动时别把 `ensure_model` 提到 `resolve_model_pref` 里去。

### 4.3 说话人前缀识别 + 开关
方括号格式与 funasr-subtitle 的导出一致，支持最长 32 字的名字和内部空格，右括号后需要空白和台词。常见音效标签（如 `[Music]`）保留在正文。冒号格式下，`SPEAKER_RE` 只把「**单个词**（不含空白/冒号）、≤20 字、且**非纯数字**」的行首前缀当说话人——避免把普通字幕里的冒号（`12:30`、`Note:`、URL）误当说话人而吞掉正文。另有「字幕含说话人前缀」开关（默认开），可对含冒号的普通字幕一键关闭识别、整行按单一音色配音。

### 4.4 视频合成——保留视频完整长度与音轨容错
配音常短于视频（末句字幕多在片尾前）。替换原声分支用 `-af apad` 把配音补静音到无限长，再由 `-shortest` 收到视频长度 → 输出恒等于视频时长（短则补静音到片尾、长则按视频截）。保留原声分支由原声轨 `amix=duration=longest,apad` 锚定长度，并使用显式流选择 `[0:a:0]` 与 `[1:a:0]`。针对无音轨的静音原视频，若保留原声因 `matches no streams` 失败，会自动降级为替换原声重新执行，避免报错中断。ffmpeg 缺失/失败 → `mux` 返回 `None`，UI 降级为只给「音频 + 字幕」并提示。

### 4.5 参数持久化 ↔ 风格
浏览器 localStorage 记录实际采样参数、音色 ID、模型与界面语言。设置风格会同时更新温度和 top_p，套用方案时直接使用保存的值。

### 4.6 界面语言
`/api/init` 一次返回三语字典、种子名称映射与音色库。React 根据 URL、已保存的选择和浏览器语言确定显示语言，切换时保留当前页面和字幕工程。

### 4.7 错误 UX
- React 在请求期间禁用写入控件，在 `finally` 中恢复。停止按钮独立于禁用区域。
- 接口返回错误翻译键：音色中途被删（文件消失）、未选行、无可导出内容等给三语友好提示。引擎抛出的真实异常**不再裸冒泡**：按消息分流——显存/内存不足给「缩短文本或换极速 0.6B」的可行动建议，其余给统一的失败提示，原始 traceback 留在启动窗口日志里（界面不弹裸堆栈，用户读不懂也没法行动，但维护者仍拿得到细节）。
- 批次部分失败不静默：结束后按 `error` 条数 汇总，并说明已完成的保留、可点选失败行重试。
- 优雅降级：ffmpeg 缺失（变速/合成）、输出目录不可写、超长时间戳等都降级而非崩溃。

### 4.8 启动与退出
- **端口回退**：优先 `EASYVOICE_PORT`，然后依次尝试 7860、7861、8600、9000、5000。只绑定 127.0.0.1。
- **退出**：关闭网页后服务仍在运行。使用页面上的退出按钮请求 Uvicorn 停机，或在启动窗口按 Ctrl+C。

### 4.9 前端构建与文件访问
Vite 开发服务器代理 `/api`。生产环境将 `frontend/dist` 挂载到根路径，API 路由优先匹配。用户通过音色 ID 试听，导出物仅允许读取 `outputs/` 内的 WAV、SRT、MP4。

### 4.10 音色库原子写入与 Windows 文件锁
`voice_library.py` 的 CRUD 使用线程级 `_LOCK` 保证进程内并发安全；文件写入使用 `_atomic_file` 上下文管理器（先写入同级临时文件并关闭文件句柄，再执行原子替换），并在 Windows 出现句柄占用（`PermissionError` winerror 5/32/33）时带递增延时重试。未引用的旧音频由 `_discard_file` 尽力清理（删除失败只记警告，不影响主流程），杜绝因并发或文件锁导致 `index.json` 或音频文件损坏。

## 5. 打包（整合包契约）

`build.ps1` 先从锁文件安装依赖并构建生产前端，再用 conda-pack 打包 Python 运行环境。步骤见 [DEVELOPMENT.md](../DEVELOPMENT.md)。

- **两个变体**：完整大包（内置 0.6B 权重，~4.6GB，超 GitHub 单文件 2GB 上限需分卷）；CPU 精简包 `-Variant cpu`（不含 CUDA 与权重，~0.5GB，模型首启在工具内下载）。
- **随包工具与校验**：固化打包 FFmpeg 9.0.2（包含 `ffmpeg.exe` 与 `ffprobe.exe`，严格校验 SHA-256 哈希），并附带对应 GPLv3 许可证与源代码获取声明。
- **打包安全防御**：`build.ps1` 内置 `Assert-DistPath` 与 `Remove-DistTree`，严禁跨出 `dist/` 目录清理，并阻断 Windows 目录联接（ReparsePoint/Junction）遍历风险。脚本严格保持 ASCII 字符集，兼容 Windows PowerShell 5.1。
- **运行时环境隔离**：`Start EasyVoice.bat` 启动时显式传递 `-E -s` 参数，并将 `Library\bin` 注入 PATH，确保嵌入式运行时不受宿主机外部环境变量或 user site-packages 污染。
- **`-Version` 必须显式传**：它决定 `dist/easyvoice-<Ver>-cuda-win-x64/`（或 `-cpu-win-x64/`）与同名 zip 的名字，默认值写死在 param 块里、不跟着 Release 走。漏传会产出与上一版同名的目录并覆盖它，故预检阶段会 `Write-Warning`。
- **文档随包是硬约束，不是附赠**：包内 README 用的是仓库里的相对链接（`DEVELOPMENT.md`、`CHANGELOG.md`、`LICENSE`、`assets/brand/screenshot*.png`、`assets/packaging/THIRD-PARTY-NOTICES.txt`、`docs/`），少拷一个，解压后对应链接就指向不存在的文件。第 4 步的清单按原相对路径建子目录拷贝，缺文件会告警而非静默跳过。**往 README 里加相对链接时，同步加进那份清单。**

## 6. 测试
`tests/` 覆盖各模块纯函数与 HTTP 接口（mock 掉真实 TTS/ffmpeg），CI 无模型下载（见 4.2 的下载边界）。运行：
```bash
python -m pytest -q
```
