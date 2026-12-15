"""Runnable example: audit a folder from Python (no CLI needed).

Usage:
    python examples/example_scan.py [folder]

Without arguments it creates a temp folder with two dummy .mp4 files and
audits that (they will show as unreadable, which demonstrates error
handling). Point it at a real video folder for real results.
Requires ffprobe on PATH for readable results.
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from media_audit_toolkit.doctor import run_doctor          # noqa: E402
from media_audit_toolkit.report import summarize, write_json_report  # noqa: E402
from media_audit_toolkit.scan import find_duplicates, find_video_files, scan_directory  # noqa: E402


def main() -> int:
    if len(sys.argv) > 1:
        root = Path(sys.argv[1])
        cleanup = None
    else:
        cleanup = tempfile.TemporaryDirectory()
        root = Path(cleanup.name)
        (root / "demo-a.mp4").write_bytes(b"not a real video" * 64)
        (root / "demo-b.mp4").write_bytes(b"not a real video" * 64)
        print(f"No folder given; auditing demo files in {root}")

    doctor = run_doctor(run_runtime_test=False)
    print(f"ffmpeg found: {doctor.ffmpeg.found}, ffprobe found: {doctor.ffprobe.found}, "
          f"NVENC: {doctor.nvenc.status}")

    results = scan_directory(root)
    duplicates = find_duplicates(find_video_files(root), hash_mode="full")
    for r in results:
        print(f"- {Path(r.path).name}: readable={r.readable} "
              f"codec={r.video_codec} res={r.resolution} fps={r.fps} "
              f"audio={r.audio_codec} issues={r.issues or 'none'}")
    print("Summary:", summarize(results, duplicates))
    print("Duplicate groups:", duplicates)

    out = write_json_report(results, root / "example-report.json", duplicates)
    print(f"JSON report: {out}")
    if cleanup:
        cleanup.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
