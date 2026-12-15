"""Environment checks: FFmpeg/FFprobe presence and NVENC usability.

NVENC is reported in two separate steps on purpose: an encoder listed by
``ffmpeg -encoders`` only proves the *build* includes it. Whether it actually
runs depends on the GPU, driver and session limits, so we also try encoding
a tiny synthetic clip and report that result separately.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from typing import Callable

Runner = Callable[..., "subprocess.CompletedProcess[str]"]
Which = Callable[[str], "str | None"]

NVENC_ENCODERS = ("h264_nvenc", "hevc_nvenc", "av1_nvenc")


@dataclass
class ToolStatus:
    name: str
    found: bool
    path: str | None = None
    version: str | None = None
    error: str | None = None


@dataclass
class NvencStatus:
    # one of: ffmpeg_missing, encoder_missing, present_not_tested,
    #         runtime_ok, runtime_failed
    status: str
    encoders_present: list[str] = field(default_factory=list)
    runtime_tested: bool = False
    runtime_ok: bool | None = None
    detail: str | None = None


@dataclass
class DoctorReport:
    ffmpeg: ToolStatus
    ffprobe: ToolStatus
    nvenc: NvencStatus

    @property
    def ok(self) -> bool:
        return self.ffmpeg.found and self.ffprobe.found

    def to_dict(self) -> dict:
        data = asdict(self)
        data["ok"] = self.ok
        return data


def check_tool(
    name: str, runner: Runner = subprocess.run, which: Which = shutil.which
) -> ToolStatus:
    path = which(name)
    if not path:
        return ToolStatus(name=name, found=False,
                          error=f"{name} not found on PATH")
    try:
        proc = runner([path, "-version"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return ToolStatus(name=name, found=True, path=path, error=str(exc))
    first_line = (proc.stdout or proc.stderr or "").strip().splitlines()
    return ToolStatus(
        name=name, found=True, path=path,
        version=first_line[0] if first_line else None,
    )


def list_nvenc_encoders(
    ffmpeg_path: str, runner: Runner = subprocess.run
) -> list[str]:
    try:
        proc = runner([ffmpeg_path, "-hide_banner", "-encoders"],
                      capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    text = proc.stdout or ""
    return [enc for enc in NVENC_ENCODERS
            if re.search(rf"\b{re.escape(enc)}\b", text)]


def test_nvenc_runtime(
    ffmpeg_path: str, encoder: str = "h264_nvenc",
    runner: Runner = subprocess.run, timeout: float = 60.0,
) -> tuple[bool, str | None]:
    """Encode a 0.1s synthetic clip to null. Returns (ok, error_detail)."""
    cmd = [
        ffmpeg_path, "-hide_banner", "-v", "error",
        "-f", "lavfi", "-i", "testsrc=duration=0.1:size=128x128:rate=10",
        "-c:v", encoder, "-f", "null", "-",
    ]
    try:
        proc = runner(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"NVENC test timed out after {timeout}s"
    except OSError as exc:
        return False, str(exc)
    if proc.returncode == 0:
        return True, None
    lines = [ln.strip() for ln in (proc.stderr or "").strip().splitlines() if ln.strip()]
    if not lines:
        return False, f"ffmpeg exited with code {proc.returncode}"
    # Prefer the root-cause line over FFmpeg's trailing bookkeeping lines.
    for marker in ("Cannot load", "No NVENC capable", "Driver does not support",
                   "OpenEncodeSessionEx failed", "Error while opening encoder"):
        for line in lines:
            if marker in line:
                return False, line
    return False, lines[0]


def check_nvenc(
    ffmpeg: ToolStatus,
    run_runtime_test: bool = True,
    runner: Runner = subprocess.run,
) -> NvencStatus:
    if not ffmpeg.found or not ffmpeg.path:
        return NvencStatus(status="ffmpeg_missing",
                           detail="FFmpeg is not installed, NVENC cannot be checked")
    present = list_nvenc_encoders(ffmpeg.path, runner=runner)
    if not present:
        return NvencStatus(
            status="encoder_missing", encoders_present=[],
            detail="This FFmpeg build has no NVENC encoder "
                   "(common with minimal/static builds).",
        )
    if not run_runtime_test:
        return NvencStatus(status="present_not_tested", encoders_present=present,
                           detail="Encoder exists in this build; runtime not tested.")
    encoder = "h264_nvenc" if "h264_nvenc" in present else present[0]
    ok, detail = test_nvenc_runtime(ffmpeg.path, encoder, runner=runner)
    return NvencStatus(
        status="runtime_ok" if ok else "runtime_failed",
        encoders_present=present, runtime_tested=True, runtime_ok=ok,
        detail=None if ok else (
            f"{encoder} is in the build but failed to run: {detail}. "
            "Check the NVIDIA driver, GPU support and session limits."
        ),
    )


def run_doctor(
    run_runtime_test: bool = True,
    runner: Runner = subprocess.run,
    which: Which = shutil.which,
) -> DoctorReport:
    ffmpeg = check_tool("ffmpeg", runner=runner, which=which)
    ffprobe = check_tool("ffprobe", runner=runner, which=which)
    nvenc = check_nvenc(ffmpeg, run_runtime_test=run_runtime_test, runner=runner)
    return DoctorReport(ffmpeg=ffmpeg, ffprobe=ffprobe, nvenc=nvenc)
