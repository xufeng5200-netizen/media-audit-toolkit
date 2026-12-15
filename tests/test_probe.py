import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from media_audit_toolkit.probe import parse_ffprobe_json, probe_file  # noqa: E402

HEALTHY = {
    "format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2", "duration": "12.5",
               "bit_rate": "8000000", "size": "12500000"},
    "streams": [
        {"codec_type": "video", "codec_name": "h264", "width": 1920,
         "height": 1080, "avg_frame_rate": "30000/1001", "r_frame_rate": "30/1"},
        {"codec_type": "audio", "codec_name": "aac"},
    ],
}
NO_AUDIO = {
    "format": {"format_name": "matroska,webm", "duration": "5", "bit_rate": "1000"},
    "streams": [
        {"codec_type": "video", "codec_name": "hevc", "width": 1280,
         "height": 720, "avg_frame_rate": "25/1"},
    ],
}


def fake_runner(payload, returncode=0, stderr=""):
    def run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd, returncode, stdout=json.dumps(payload), stderr=stderr)
    return run


class ParseTests(unittest.TestCase):
    def test_healthy_file(self):
        info = parse_ffprobe_json(HEALTHY, "clip.mp4")
        self.assertTrue(info.readable)
        self.assertEqual(info.video_codec, "h264")
        self.assertEqual(info.audio_codec, "aac")
        self.assertEqual(info.resolution, "1920x1080")
        self.assertAlmostEqual(info.fps, 29.97, places=2)
        self.assertEqual(info.duration_seconds, 12.5)
        self.assertEqual(info.bitrate_bps, 8000000)
        self.assertTrue(info.has_audio)
        self.assertEqual(info.issues, [])

    def test_missing_audio_flagged(self):
        info = parse_ffprobe_json(NO_AUDIO, "silent.mkv")
        self.assertFalse(info.has_audio)
        self.assertIn("missing_audio", info.issues)

    def test_abnormal_resolution_and_fps(self):
        data = {"format": {"duration": "1"}, "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 8,
             "height": 8, "avg_frame_rate": "1000/1"},
            {"codec_type": "audio", "codec_name": "aac"}]}
        info = parse_ffprobe_json(data, "tiny.mp4")
        self.assertIn("abnormal_resolution", info.issues)
        self.assertIn("abnormal_fps", info.issues)

    def test_odd_dimensions_flagged(self):
        data = {"format": {"duration": "1"}, "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1279,
             "height": 719, "avg_frame_rate": "24/1"},
            {"codec_type": "audio", "codec_name": "aac"}]}
        self.assertIn("odd_dimensions",
                      parse_ffprobe_json(data, "odd.mp4").issues)

    def test_empty_probe_is_unreadable(self):
        info = parse_ffprobe_json({}, "broken.mp4")
        self.assertFalse(info.readable)
        self.assertEqual(info.issues, ["unreadable"])


class ProbeFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "clip.mp4"
        self.file.write_bytes(b"\x00" * 2048)

    def tearDown(self):
        self.tmp.cleanup()

    def test_probe_with_mocked_ffprobe(self):
        info = probe_file(self.file, runner=fake_runner(HEALTHY))
        self.assertTrue(info.readable)
        self.assertEqual(info.size_bytes, 2048)

    def test_ffprobe_failure_is_unreadable_not_exception(self):
        info = probe_file(self.file, runner=fake_runner(
            {}, returncode=1, stderr="Invalid data found when processing input"))
        self.assertFalse(info.readable)
        self.assertIn("Invalid data", info.error)

    def test_missing_ffprobe_binary(self):
        def run(cmd, **kwargs):
            raise FileNotFoundError("nope")
        info = probe_file(self.file, ffprobe="ffprobe-xyz", runner=run)
        self.assertFalse(info.readable)
        self.assertIn("ffprobe not found", info.error)

    def test_empty_file_short_circuits(self):
        empty = Path(self.tmp.name) / "empty.mp4"
        empty.write_bytes(b"")
        def run(cmd, **kwargs):  # must not be called
            raise AssertionError("runner should not run for empty files")
        info = probe_file(empty, runner=run)
        self.assertEqual(info.issues, ["unreadable"])
        self.assertIn("empty", info.error)


if __name__ == "__main__":
    unittest.main()
