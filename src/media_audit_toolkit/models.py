"""Data models shared across the package."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class VideoInfo:
    """Result of probing a single file. Fields are None when unknown."""

    path: str
    size_bytes: int | None = None
    readable: bool = False
    error: str | None = None
    container: str | None = None
    duration_seconds: float | None = None
    bitrate_bps: int | None = None
    video_codec: str | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    audio_codec: str | None = None
    audio_streams: int = 0
    video_streams: int = 0
    issues: list[str] = field(default_factory=list)

    @property
    def has_audio(self) -> bool:
        return self.audio_streams > 0

    @property
    def resolution(self) -> str | None:
        if self.width and self.height:
            return f"{self.width}x{self.height}"
        return None

    def to_dict(self) -> dict:
        data = asdict(self)
        data["has_audio"] = self.has_audio
        data["resolution"] = self.resolution
        return data
