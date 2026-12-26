"""Device selection, model/prompt caches and request-local sampling state."""
from collections import OrderedDict
from contextlib import contextmanager, nullcontext
import os
import threading

from app import config
from app.engine import models

_CUDA_USABLE: bool | None = None
_INCOMPATIBLE_CUDA_MARKERS = (
    "no kernel image is available",
    "invalid device function",
)


def _is_incompatible_cuda_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(marker in msg for marker in _INCOMPATIBLE_CUDA_MARKERS)


def _disable_cuda(exc: BaseException) -> None:
    global _CUDA_USABLE
    if _CUDA_USABLE is not False:
        print(
            "检测到当前显卡与随包 CUDA 内核不兼容，已自动切换为 CPU 模式。\n"
            f"GPU CUDA kernel is incompatible with this build; falling back to CPU. ({exc})",
            flush=True,
        )
    _CUDA_USABLE = False
    for key in [k for k in _MODEL_CACHE if k[1] == "cuda"]:
        _MODEL_CACHE.pop(key, None)
    for key in [k for k in _PROMPT_CACHE if k[2] == "cuda"]:
        _PROMPT_CACHE.pop(key, None)


def _cuda_available() -> bool:
    """探测 CUDA 是否真能执行核函数：不仅看 is_available()，还跑一次 1 元素张量 + synchronize()。

    设 EASYVOICE_FORCE_CPU=1 可强制跳过显卡（排障/对比）。
    驱动可见但架构不被当前 PyTorch wheel 覆盖时（no kernel image / invalid device function），
    在本次进程内禁用 CUDA 并回退 CPU，避免在首次合成时才崩。
    """
    global _CUDA_USABLE
    if os.environ.get("EASYVOICE_FORCE_CPU", "").strip().lower() in {"1", "true", "yes", "on"}:
        return False
    if _CUDA_USABLE is not None:
        return _CUDA_USABLE
    try:
        import torch
    except Exception:
        return False
    if not torch.cuda.is_available():
        return False
    try:
        torch.ones(1, device="cuda:0").add_(1)
        torch.cuda.synchronize()
    except RuntimeError as exc:
        if _is_incompatible_cuda_error(exc):
            _disable_cuda(exc)
            return False
        raise
    _CUDA_USABLE = True
    return True


def is_gpu() -> bool:
    return _cuda_available()


def resolve_model_pref(pref):
    """pref: 'auto' | '0.6b' | '1.7b' → (device, model_id)。设备/默认档的唯一策略源。
    CPU 永远 0.6B(忽略 pref)；GPU: auto=有1.7B就用否则0.6B，显式档照选。
    不在此下载——下载由 _prep_generation 懒触发。"""
    if not _cuda_available():
        return ("cpu", config.MODEL_06B)
    if pref == "1.7b":
        return ("cuda", config.MODEL_17B)
    if pref == "0.6b":
        return ("cuda", config.MODEL_06B)
    return ("cuda", config.MODEL_17B if models.has_17b_downloaded() else config.MODEL_06B)


class _RequestRng:
    """固定种子请求的 Torch 随机状态，每个分段接着上一段采样。"""

    def __init__(self, seed, device):
        self._seed = seed
        self._cuda = device == "cuda"
        self._cpu_state = None
        self._cuda_state = None

    @contextmanager
    def activate(self):
        import torch

        # 调用方持有推理锁。仅交换 CPU 和模型使用的 cuda:0 的默认状态。
        with torch.random.fork_rng(devices=[0] if self._cuda else []):
            if self._cpu_state is None:
                self._cpu_state = torch.Generator().manual_seed(self._seed).get_state()
                if self._cuda:
                    self._cuda_state = torch.Generator(device="cuda:0").manual_seed(self._seed).get_state()
            torch.set_rng_state(self._cpu_state)
            if self._cuda:
                torch.cuda.set_rng_state(self._cuda_state, device=0)
            yield
            self._cpu_state = torch.get_rng_state()
            if self._cuda:
                self._cuda_state = torch.cuda.get_rng_state(device=0)


def _prep_generation(model_pref, seed):
    """两个合成入口（synthesize / synthesize_one）的公共前置：
    解析模型档位 → 仅 1.7B 懒下载（0.6B 是常驻基座、启动已 ensure，引擎路径不触碰 ensure_model，
    测试/CI 无下载风险）→ 若 seed>0 则构造隔离的 _RequestRng 保持跨分段/跨句采样连续性，0 则自然变化。
    返回 (device, source, rng)。"""
    device, model_id = resolve_model_pref(model_pref)
    source = models.ensure_model(model_id) if model_id == config.MODEL_17B else models.resolve_model_dir(model_id)
    seed = int(seed or 0)
    return device, source, _RequestRng(seed, device) if seed > 0 else None


_MODEL_CACHE = {}
_PROMPT_CACHE = OrderedDict()
_PROMPT_CACHE_MAX = 64
# 跨 Tab 串行化前向、音色特征提取和冷加载，避免并发访问模型或扰动 Torch 默认随机状态。
_INFER_LOCK = threading.Lock()


def _load(source: str, device: str):
    key = (source, device)
    if key in _MODEL_CACHE:
        return _MODEL_CACHE[key]
    with _INFER_LOCK:                      # 双检锁：预热线程与生成请求不会重复加载
        if key not in _MODEL_CACHE:
            import torch
            from qwen_tts import Qwen3TTSModel  # 见 SPIKE §3
            device_map = "cuda:0" if device == "cuda" else "cpu"
            dtype = torch.bfloat16 if device == "cuda" else torch.float32
            _MODEL_CACHE[key] = Qwen3TTSModel.from_pretrained(
                source, device_map=device_map, dtype=dtype)
    return _MODEL_CACHE[key]


def warmup() -> None:
    """后台预加载模型，避免首次生成时的加载等待；出错静默(真正生成时会再报)。"""
    try:
        device, model_id = resolve_model_pref("auto")
        _load(models.resolve_model_dir(model_id), device)
    except Exception:
        pass


def _get_voice_clone_prompt(model, source: str, device: str, ref_audio_path: str):
    """按 (模型实例, 权重路径, 设备, 参考音频绝对路径, mtime_ns, size) 缓存 x-vector 音色特征。
    调用方须持有 _INFER_LOCK。若模型未提供两阶段接口或文件不存在(交由下游报错)，返回 None。"""
    creator = getattr(model, "create_voice_clone_prompt", None)
    if not callable(creator) or not ref_audio_path:
        return None
    try:
        abs_path = os.path.abspath(ref_audio_path)
        st = os.stat(abs_path)
    except OSError:
        return None
    key = (id(model), source, device, abs_path, st.st_mtime_ns, st.st_size)
    cached = _PROMPT_CACHE.get(key)
    if cached is not None:
        _PROMPT_CACHE.move_to_end(key)
        return cached
    prompt = creator(ref_audio=ref_audio_path, x_vector_only_mode=True)
    _PROMPT_CACHE[key] = prompt
    while len(_PROMPT_CACHE) > _PROMPT_CACHE_MAX:
        _PROMPT_CACHE.popitem(last=False)
    return prompt


def _raw_synthesize(text, lang, ref_audio_path, device, source,
                    temperature=0.9, top_p=0.9, top_k=50,
                    repetition_penalty=1.0, max_new_tokens=2048, ref_text=None, rng=None):
    try:
        model = _load(source, device)
        # 见 SPIKE §5a / §7: 返回 (List[np.ndarray], 24000)
        kwargs = dict(
            text=text, language=lang,
            non_streaming_mode=True, do_sample=True,
            temperature=temperature, top_p=top_p, top_k=top_k,
            repetition_penalty=repetition_penalty, max_new_tokens=max_new_tokens,
        )
        # 始终用 x-vector 克隆模式。ICL(x_vector_only_mode=False + ref_text) 实测会把参考文字稿
        # 诵进输出(+ref_text 时长)，已移除该路径；ref_text 参数保留但忽略。
        with _INFER_LOCK:
            # 特征提取在锁内、_RequestRng 之外执行：既保证线程安全，又不让缓存命中与否影响固定种子状态。
            prompt = _get_voice_clone_prompt(model, source, device, ref_audio_path)
            if prompt is not None:
                kwargs["voice_clone_prompt"] = prompt
            else:
                kwargs["ref_audio"] = ref_audio_path
                kwargs["x_vector_only_mode"] = True
            with (rng.activate() if rng is not None else nullcontext()):
                wavs, sr = model.generate_voice_clone(**kwargs)
        return wavs, sr
    except RuntimeError as exc:
        if device == "cuda" and _is_incompatible_cuda_error(exc):
            _disable_cuda(exc)
            cpu_source = models.resolve_model_dir(config.MODEL_06B)
            cpu_rng = _RequestRng(rng._seed, "cpu") if rng is not None else None
            return _raw_synthesize(
                text, lang, ref_audio_path, "cpu", cpu_source,
                temperature=temperature, top_p=top_p, top_k=top_k,
                repetition_penalty=repetition_penalty, max_new_tokens=max_new_tokens,
                ref_text=ref_text, rng=cpu_rng,
            )
        raise
