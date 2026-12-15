import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from media_audit_toolkit import cli  # noqa: E402
from media_audit_toolkit.doctor import run_doctor  # noqa: E402
from media_audit_toolkit.models import VideoInfo  # noqa: E402
from media_audit_toolkit.report import write_csv_report, write_json_report  # noqa: E402


def sample_results():
    return [
        VideoInfo(path="a.mp4", readable=True, video_codec="h264", width=1920,
                  height=1080, fps=30.0, audio_codec="aac", audio_streams=1,
                  video_streams=1, duration_seconds=10.0),
        VideoInfo(path="b.mp4", readable=False, error="broken",
                  issues=["unreadable"]),
    ]


class ReportTests(unittest.TestCase):
    def test_json_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = write_json_report(sample_results(), Path(tmp) / "r.json",
                                    duplicates=[["a.mp4", "copy.mp4"]])
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["summary"]["total_files"], 2)
            self.assertEqual(data["summary"]["unreadable"], 1)
            self.assertEqual(data["summary"]["duplicate_groups"], 1)
            self.assertEqual(data["files"][0]["resolution"], "1920x1080")

    def test_csv_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = write_csv_report(sample_results(), Path(tmp) / "r.csv")
            rows = list(csv.DictReader(io.StringIO(
                out.read_text(encoding="utf-8-sig"))))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["video_codec"], "h264")
            self.assertEqual(rows[1]["issues"], "unreadable")


def doctor_runner_factory(encoders_stdout, nvenc_rc=0):
    def run(cmd, **kwargs):
        if "-version" in cmd:
            return subprocess.CompletedProcess(
                cmd, 0, stdout=f"{Path(cmd[0]).name} version 6.1\n", stderr="")
        if "-encoders" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout=encoders_stdout,
                                               stderr="")
        # runtime encode test
        return subprocess.CompletedProcess(
            cmd, nvenc_rc, stdout="",
            stderr="" if nvenc_rc == 0 else "Cannot load libcuda.so.1")
    return run


class DoctorTests(unittest.TestCase):
    def which(self, name):
        return f"/usr/bin/{name}"

    def test_nvenc_present_and_runtime_ok(self):
        report = run_doctor(
            runner=doctor_runner_factory(" V....D h264_nvenc  NVIDIA NVENC\n"),
            which=self.which)
        self.assertTrue(report.ok)
        self.assertEqual(report.nvenc.status, "runtime_ok")
        self.assertEqual(report.ffmpeg.version, "ffmpeg version 6.1")

    def test_nvenc_present_but_runtime_fails(self):
        # The key distinction: encoder in build != encoder actually works.
        report = run_doctor(
            runner=doctor_runner_factory(" V....D h264_nvenc\n", nvenc_rc=1),
            which=self.which)
        self.assertEqual(report.nvenc.status, "runtime_failed")
        self.assertIn("h264_nvenc", report.nvenc.encoders_present)
        self.assertIn("libcuda", report.nvenc.detail)

    def test_nvenc_encoder_missing(self):
        report = run_doctor(
            runner=doctor_runner_factory(" V....D libx264\n"), which=self.which)
        self.assertEqual(report.nvenc.status, "encoder_missing")

    def test_ffmpeg_not_installed(self):
        report = run_doctor(runner=doctor_runner_factory(""),
                            which=lambda name: None)
        self.assertFalse(report.ok)
        self.assertEqual(report.nvenc.status, "ffmpeg_missing")


class CliTests(unittest.TestCase):
    def test_help_exits_zero(self):
        with redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                cli.main(["--help"])
        self.assertEqual(ctx.exception.code, 0)

    def test_scan_missing_path_returns_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = cli.main(["scan", str(Path(tmp) / "nope")])
        self.assertEqual(code, 2)

    def test_scan_writes_reports_with_mocked_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.mp4").write_bytes(b"x" * 10)
            fake = [VideoInfo(path=str(root / "a.mp4"), readable=True,
                              video_codec="h264", audio_streams=1,
                              video_streams=1)]
            with mock.patch.object(cli, "scan_directory", return_value=fake):
                with redirect_stdout(io.StringIO()) as out:
                    code = cli.main(["scan", str(root),
                                     "--output", str(root / "report")])
            self.assertEqual(code, 0)
            self.assertTrue((root / "report.json").exists())
            self.assertTrue((root / "report.csv").exists())
            self.assertIn("Scanned 1 file(s)", out.getvalue())

    def test_duplicates_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.mp4").write_bytes(b"dup" * 10)
            (root / "b.mp4").write_bytes(b"dup" * 10)
            with redirect_stdout(io.StringIO()) as out:
                code = cli.main(["duplicates", str(root)])
            self.assertEqual(code, 0)
            self.assertIn("1 duplicate group", out.getvalue())


if __name__ == "__main__":
    unittest.main()
