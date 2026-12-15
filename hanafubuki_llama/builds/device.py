"""Reuse the host PyTorch detector. No PyTorch installation is needed."""

from __future__ import annotations

import ctypes.util
import os
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Device:
    category: str
    names: tuple[str, ...] = ()
    cuda: float = 0.0
    capability: float = 0.0
    rocm: bool = False
    failed: bool = False


def detect() -> Device:
    try:
        from sd_webui_all_in_one.pytorch_manager import gpu_detector

        cards = gpu_detector.get_gpu_list()
        category = gpu_detector.auto_detect_pytorch_device_category(cards)
        names = tuple(str(c["Name"]) for c in cards if c.get("Name"))
        if category == "cuda":
            return Device(
                category, names, gpu_detector.get_cuda_version(), gpu_detector.get_cuda_comp_cap()
            )
        if category == "rocm":
            return Device(category, names, rocm=rocm_runtime())
        return Device(category, names)
    except Exception:
        # Detection is optional. Manual choices remain usable even on a broken GPU driver.
        return Device("cpu", failed=True)


def rocm_runtime() -> bool:
    if os.name == "nt":
        return bool(
            shutil.which("amdhip64.dll")
            or shutil.which("amdhip64_6.dll")
            or shutil.which("hipconfig")
        )
    return os.access("/dev/kfd", os.R_OK | os.W_OK) and bool(
        ctypes.util.find_library("amdhip64") or Path("/opt/rocm/lib/libamdhip64.so").is_file()
    )
