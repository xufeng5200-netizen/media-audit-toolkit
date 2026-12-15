"""CSV / JSON report export."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from .models import VideoInfo

CSV_FIELDS = [
    "path", "size_bytes", "readable", "container", "duration_seconds",
    "bitrate_bps", "video_codec", "width", "height", "resolution", "fps",
    "audio_codec", "audio_streams", "has_audio", "issues", "error",
]


def summarize(results: list[VideoInfo], duplicates: list[list[str]] | None = None) -> dict:
    issue_counts: dict[str, int] = {}
    for r in results:
        for issue in r.issues:
            issue_counts[issue] = issue_counts.get(issue, 0) + 1
    return {
        "total_files": len(results),
        "readable": sum(1 for r in results if r.readable),
        "unreadable": sum(1 for r in results if not r.readable),
        "with_issues": sum(1 for r in results if r.issues),
        "missing_audio": issue_counts.get("missing_audio", 0),
        "issue_counts": issue_counts,
        "duplicate_groups": len(duplicates or []),
        "duplicate_files": sum(len(g) for g in (duplicates or [])),
    }


def build_report(
    results: list[VideoInfo], duplicates: list[list[str]] | None = None
) -> dict:
    return {
        "summary": summarize(results, duplicates),
        "files": [r.to_dict() for r in results],
        "duplicates": duplicates or [],
    }


def write_json_report(
    results: list[VideoInfo],
    output: str | Path,
    duplicates: list[list[str]] | None = None,
) -> Path:
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(build_report(results, duplicates), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output


def write_csv_report(results: Iterable[VideoInfo], output: str | Path) -> Path:
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig so Excel on Windows renders non-ASCII paths correctly.
    with output.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for r in results:
            row = r.to_dict()
            row["issues"] = ";".join(r.issues)
            writer.writerow({k: row.get(k) for k in CSV_FIELDS})
    return output
