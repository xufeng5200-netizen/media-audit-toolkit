"""Command-line interface: scan / duplicates / doctor subcommands."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .doctor import run_doctor
from .report import summarize, write_csv_report, write_json_report
from .scan import find_duplicates, find_video_files, scan_directory


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="media-audit",
        description="Batch-audit video files: codecs, resolution, fps, "
                    "missing audio, unreadable files and duplicates.",
    )
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="probe video files and write a report")
    scan.add_argument("path", help="directory (or single video file) to scan")
    scan.add_argument("--no-recursive", action="store_true",
                      help="only scan the top-level directory")
    scan.add_argument("--format", choices=("json", "csv", "both"), default="both",
                      help="report format (default: both)")
    scan.add_argument("--output", default="media-audit-report",
                      help="output path prefix (default: media-audit-report); "
                           ".json/.csv are appended")
    scan.add_argument("--ffprobe", default="ffprobe",
                      help="path to ffprobe executable (default: ffprobe on PATH)")
    scan.add_argument("--duplicates", action="store_true",
                      help="also detect duplicate files and include them in JSON")
    scan.add_argument("--hash-mode", choices=("full", "partial"), default="full",
                      help="duplicate hashing mode (default: full)")
    scan.add_argument("--fail-on-issues", action="store_true",
                      help="exit with code 1 if any file has issues")

    dup = sub.add_parser("duplicates", help="find duplicate video files")
    dup.add_argument("path", help="directory to search")
    dup.add_argument("--no-recursive", action="store_true")
    dup.add_argument("--hash-mode", choices=("full", "partial"), default="full",
                     help="full = authoritative; partial = fast head/tail hash")
    dup.add_argument("--json", action="store_true", help="print JSON instead of text")

    doc = sub.add_parser("doctor", help="check FFmpeg/FFprobe and NVENC")
    doc.add_argument("--json", action="store_true", help="print JSON instead of text")
    doc.add_argument("--skip-nvenc-test", action="store_true",
                     help="only check encoder presence, do not run the encode test")
    return parser


def _cmd_scan(args: argparse.Namespace) -> int:
    try:
        results = scan_directory(
            args.path, recursive=not args.no_recursive, ffprobe=args.ffprobe)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    duplicates = None
    if args.duplicates:
        files = find_video_files(args.path, recursive=not args.no_recursive)
        duplicates = find_duplicates(files, hash_mode=args.hash_mode)

    written: list[Path] = []
    if args.format in ("json", "both"):
        written.append(write_json_report(results, f"{args.output}.json", duplicates))
    if args.format in ("csv", "both"):
        written.append(write_csv_report(results, f"{args.output}.csv"))

    summary = summarize(results, duplicates)
    print(f"Scanned {summary['total_files']} file(s): "
          f"{summary['readable']} readable, {summary['unreadable']} unreadable, "
          f"{summary['with_issues']} with issues "
          f"({summary['missing_audio']} missing audio).")
    if summary["issue_counts"]:
        print("Issues: " + ", ".join(
            f"{k}={v}" for k, v in sorted(summary["issue_counts"].items())))
    if duplicates is not None:
        print(f"Duplicate groups: {summary['duplicate_groups']} "
              f"({summary['duplicate_files']} files).")
    for path in written:
        print(f"Report written: {path}")
    if args.fail_on_issues and summary["with_issues"]:
        return 1
    return 0


def _cmd_duplicates(args: argparse.Namespace) -> int:
    try:
        files = find_video_files(args.path, recursive=not args.no_recursive)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    groups = find_duplicates(files, hash_mode=args.hash_mode)
    if args.json:
        print(json.dumps({"duplicate_groups": groups}, ensure_ascii=False, indent=2))
    elif not groups:
        print(f"No duplicates found among {len(files)} video file(s).")
    else:
        print(f"Found {len(groups)} duplicate group(s):")
        for i, group in enumerate(groups, 1):
            print(f"  group {i}:")
            for path in group:
                print(f"    {path}")
        if args.hash_mode == "partial":
            print("Note: partial hashing can produce false positives; "
                  "confirm with --hash-mode full before deleting.")
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    report = run_doctor(run_runtime_test=not args.skip_nvenc_test)
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        for tool in (report.ffmpeg, report.ffprobe):
            if tool.found:
                print(f"[ok]   {tool.name}: {tool.path}")
                if tool.version:
                    print(f"       {tool.version}")
            else:
                print(f"[miss] {tool.name}: not found on PATH "
                      "(install FFmpeg: https://ffmpeg.org/download.html)")
        nv = report.nvenc
        print(f"NVENC status: {nv.status}")
        if nv.encoders_present:
            print(f"  encoders in build: {', '.join(nv.encoders_present)}")
        if nv.detail:
            print(f"  {nv.detail}")
    return 0 if report.ok else 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {"scan": _cmd_scan, "duplicates": _cmd_duplicates,
                "doctor": _cmd_doctor}
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
