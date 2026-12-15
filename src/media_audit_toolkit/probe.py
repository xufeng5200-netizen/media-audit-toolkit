"""Probe video files with ffprobe and flag anomalies."""
from __future__ import annotations

import json
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import Callable

from .models import VideoInfo

# Anomaly thresholds. Deliberately generous so legitimate footage
# (vertical video, slow-motion, 8K) is not flagged.
MIN_DIMENSION = 16
MAX_DIMENSION = 16384
MIN_FPS = 1.0
MAX_FPS = 240.0

Runner = Callable[..., "subprocess.CompletedProcess[str]"]


def _parse_fps(rate: str | None) -> float | None:
    """Parse ffprobe frame-rate strings like '30000/1001' or '25/1'."""
    if not rate:
        return None
    try:
        value = float(Fraction(rate))
    except (ValueError, ZeroDivisionError):
        return None
    return value if value > 0 else None


def _to_float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def detect_issues(info: VideoInfo) -> list[str]:
    """Return anomaly codes for a probed file (empty list = healthy)."""
    issues: list[str] = []
    if not info.readable:
        return ["unreadable"]
    if info.video_streams == 0:
        issues.append("no_video_stream")
    if not info.has_audio:
        issues.append("missing_audio")
    if info.width is None or info.height is None:
        if info.video_streams > 0:
            issues.append("unknown_resolution")
    elif not (
        MIN_DIMENSION <= info.width <= MAX_DIMENSION
        and MIN_DIMENSION <= info.height <= MAX_DIMENSION
    ):
        issues.append("abnormal_resolution")
    elif info.width % 2 or info.height % 2:
        # Odd dimensions break many encoders (incl. NVENC/H.264 4:2:0).
        issues.append("odd_dimensions")
    if info.video_streams > 0:
        if info.fps is None:
            issues.append("unknown_fps")
        elif not (MIN_FPS <= info.fps <= MAX_FPS):
            issues.append("abnormal_fps")
    if info.duration_seconds is not None and info.duration_seconds <= 0:
        issues.append("zero_duration")
    return issues


def parse_ffprobe_json(data: dict, path: str | Path) -> VideoInfo:
    """Build a VideoInfo from parsed `ffprobe -show_format -show_streams` JSON."""
    p = Path(path)
    info = VideoInfo(path=str(p))
    try:
        info.size_bytes = p.stat().st_size
    except OSError:
        info.size_bytes = None

    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    if not fmt and not streams:
        info.error = "ffprobe returned no format or stream information"
        info.issues = detect_issues(info)
        return info

    info.readable = True
    info.container = fmt.get("format_name")
    info.duration_seconds = _to_float(fmt.get("duration"))
    info.bitrate_bps = _to_int(fmt.get("bit_rate"))
    if info.size_bytes is None:
        info.size_bytes = _to_int(fmt.get("size"))

    for stream in streams:
        codec_type = stream.get("codec_type")
        if codec_type == "video":
            info.video_streams += 1
            if info.video_codec is None:  # keep the first (primary) stream
                info.video_codec = stream.get("codec_name")
                info.width = _to_int(stream.get("width"))
                info.height = _to_int(stream.get("height"))
                info.fps = _parse_fps(
                    stream.get("avg_frame_rate") or stream.get("r_frame_rate")
                )
                if info.bitrate_bps is None:
                    info.bitrate_bps = _to_int(stream.get("bit_rate"))
                if info.duration_seconds is None:
                    info.duration_seconds = _to_float(stream.get("duration"))
        elif codec_type == "audio":
            info.audio_streams += 1
            if info.audio_codec is None:
                info.audio_codec = stream.get("codec_name")

    info.issues = detect_issues(info)
    return info


def probe_file(
    path: str | Path,
    ffprobe: str = "ffprobe",
    runner: Runner = subprocess.run,
    timeout: float = 60.0,
) -> VideoInfo:
    """Probe one file. Never raises for a bad file; errors land in the result."""
    p = Path(path)
    info = VideoInfo(path=str(p))
    try:
        info.size_bytes = p.stat().st_size
    except OSError as exc:
        info.error = f"cannot stat file: {exc}"
        info.issues = ["unreadable"]
        return info
    if info.size_bytes == 0:
        info.error = "file is empty (0 bytes)"
        info.issues = ["unreadable"]
        return info

    cmd = [
        ffprobe, "-v", "error",
        "-show_format", "-show_streams",
        "-of", "json",
        str(p),
    ]
    try:
        proc = runner(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        info.error = f"ffprobe not found: {ffprobe!r} (install FFmpeg or pass --ffprobe)"
        info.issues = ["unreadable"]
        return info
    except subprocess.TimeoutExpired:
        info.error = f"ffprobe timed out after {timeout}s"
        info.issues = ["unreadable"]
        return info
    except OSError as exc:
        info.error = f"failed to run ffprobe: {exc}"
        info.issues = ["unreadable"]
        return info

    if proc.returncode != 0:
        detail = (proc.stderr or "").strip().splitlines()
        info.error = detail[-1] if detail else f"ffprobe exited with code {proc.returncode}"
        info.issues = ["unreadable"]
        return info
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        info.error = f"could not parse ffprobe output: {exc}"
        info.issues = ["unreadable"]
        return info
    return parse_ffprobe_json(data, p)
