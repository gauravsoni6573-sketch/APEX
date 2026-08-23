"""
ModelManager.py — Dynamic Hardware Detection, RAM Conservation & Resilient Caching
==============================================================================
Intelligently manages PyTorch models, tokenizers, and spaCy pipelines across
arbitrary hardware targets (low-end CPUs with 4-8 GB RAM up to multi-GPU rigs).
Implements automatic memory conservation (unloading idle models) to prevent OOM errors.
"""

import os
import sys
import gc
import ctypes
import threading
from paths import MODELS_DIR

# ── Hardware Detection ────────────────────────────────────────────────────────
def get_system_ram_gb():
    """Return total and available RAM in GB using Windows ctypes (no external dependencies)."""
    try:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        total_gb = stat.ullTotalPhys / (1024 ** 3)
        avail_gb = stat.ullAvailPhys / (1024 ** 3)
        return total_gb, avail_gb
    except Exception:
        # Fallback if ctypes fails
        return 8.0, 4.0


class ModelManager:
    _lock = threading.Lock()
    _active_models = {}  # key: 'chat' | 'seq2seq', value: dict with model, tokenizer
    _low_spec_mode = None
    _device = None
    _torch_dtype = None

    @classmethod
    def analyze_hardware(cls):
        """Analyze system memory and GPU acceleration capability. Returns (total_gb, avail_gb)."""
        if cls._low_spec_mode is not None:
            return

        total_ram, avail_ram = get_system_ram_gb()
        has_gpu = False
        dtype = "auto"

        try:
            import torch
            has_gpu = torch.cuda.is_available()
            if has_gpu:
                # Use bfloat16 or float16 on GPU to save memory and boost speed
                if torch.cuda.is_bf16_supported():
                    dtype = torch.bfloat16
                else:
                    dtype = torch.float16
        except Exception:
            pass

        # Low spec mode: total RAM <= 12 GB or available RAM <= 3.5 GB without GPU
        # (Covers 4 GB, 6 GB, 8 GB RAM laptops — common for students)
        cls._low_spec_mode = (total_ram <= 12.0) or (avail_ram <= 3.5 and not has_gpu)
        cls._device = "cuda" if has_gpu else "cpu"
        cls._torch_dtype = dtype

        print(f"[ModelManager] Hardware Spec Analysis: Total RAM={total_ram:.1f}GB | Avail={avail_ram:.1f}GB | GPU={has_gpu} | LowSpecMode={cls._low_spec_mode}")

    @classmethod
    def is_low_spec_mode(cls):
        cls.analyze_hardware()
        return cls._low_spec_mode

    @classmethod
    def get_torch_dtype(cls):
        cls.analyze_hardware()
        return cls._torch_dtype

    @classmethod
    def get_device(cls):
        cls.analyze_hardware()
        return cls._device

    @classmethod
    def prepare_for_model(cls, target_type: str):
        """
        In low-spec mode, unload conflicting models from memory before loading a new one.
        target_type: 'chat' (Qwen2.5) or 'seq2seq' (distilBART).
        """
        cls.analyze_hardware()
        if not cls._low_spec_mode:
            return  # High-spec systems can keep all models in RAM simultaneously

        with cls._lock:
            # If loading 'chat', unload 'seq2seq'
            if target_type == "chat" and "seq2seq" in cls._active_models:
                print("[ModelManager] Low-spec mode active -> Unloading Seq2Seq (Summarizer/Quiz) model to free memory for Chat Engine...")
                cls._unload_model_unlocked("seq2seq")
            # If loading 'seq2seq', unload 'chat'
            elif target_type == "seq2seq" and "chat" in cls._active_models:
                print("[ModelManager] Low-spec mode active -> Unloading Chat Engine model to free memory for Summarizer/Quiz...")
                cls._unload_model_unlocked("chat")

    @classmethod
    def register_model(cls, model_type: str, model_obj, tokenizer_obj):
        with cls._lock:
            cls._active_models[model_type] = {
                "model": model_obj,
                "tokenizer": tokenizer_obj
            }

    @classmethod
    def get_model(cls, model_type: str):
        with cls._lock:
            data = cls._active_models.get(model_type)
            if data:
                return data["model"], data["tokenizer"]
            return None, None

    @classmethod
    def unload_model(cls, model_type: str):
        with cls._lock:
            cls._unload_model_unlocked(model_type)

    @classmethod
    def _unload_model_unlocked(cls, model_type: str):
        if model_type in cls._active_models:
            data = cls._active_models.pop(model_type)
            try:
                del data["model"]
                del data["tokenizer"]
            except Exception:
                pass
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass
            print(f"[ModelManager] Successfully unloaded model '{model_type}' from RAM.")

    @classmethod
    def is_huggingface_model_cached(cls, model_name: str) -> bool:
        """Check if a HuggingFace model exists locally (bundled or cached)."""
        # Check bundled inside _MEIPASS
        if hasattr(sys, "_MEIPASS"):
            local_dir = os.path.join(sys._MEIPASS, "models", model_name.replace("/", "_"))
            if os.path.exists(local_dir) and os.listdir(local_dir):
                return True

        # Check local cache or user APEX models dir
        try:
            # Bug 6 fix: _get_cache_file_to_return was removed from newer transformers — don't import it
            from transformers.utils.hub import try_to_load_from_cache  # noqa: F401
            # Simple check via cache lookup or directory existence
            cache_path = os.path.join(MODELS_DIR, model_name.replace("/", "_"))
            if os.path.exists(cache_path) and os.listdir(cache_path):
                return True
        except Exception:
            pass

        # Check standard HF hub cache
        try:
            from huggingface_hub import scan_cache_dir
            hf_cache = scan_cache_dir()
            for repo in hf_cache.repos:
                if repo.repo_id == model_name:
                    return True
        except Exception:
            pass

        return False
