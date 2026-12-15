import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from media_audit_toolkit.models import VideoInfo  # noqa: E402
from media_audit_toolkit.scan import (  # noqa: E402
    find_duplicates, find_video_files, scan_directory)


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "a.mp4").write_bytes(b"A" * 100)
        (root / "b.MKV").write_bytes(b"B" * 100)       # case-insensitive ext
        (root / "notes.txt").write_bytes(b"hello")      # ignored
        sub = root / "sub"
        sub.mkdir()
        (sub / "c.mov").write_bytes(b"C" * 50)
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def test_recursive_scan(self):
        names = [p.name for p in find_video_files(self.root)]
        self.assertEqual(names, ["a.mp4", "b.MKV", "c.mov"])

    def test_non_recursive_scan(self):
        names = [p.name for p in find_video_files(self.root, recursive=False)]
        self.assertEqual(names, ["a.mp4", "b.MKV"])

    def test_missing_path_raises(self):
        with self.assertRaises(FileNotFoundError):
            find_video_files(self.root / "does-not-exist")

    def test_scan_directory_with_injected_probe(self):
        results = scan_directory(
            self.root,
            probe_func=lambda p: VideoInfo(path=str(p), readable=True))
        self.assertEqual(len(results), 3)
        self.assertTrue(all(r.readable for r in results))


class DuplicateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "one.mp4").write_bytes(b"same-content" * 100)
        (root / "two.mp4").write_bytes(b"same-content" * 100)
        (root / "diff.mp4").write_bytes(b"other-content" * 100)  # diff size/content
        (root / "empty.mp4").write_bytes(b"")
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_hash_duplicates(self):
        groups = find_duplicates(find_video_files(self.root), hash_mode="full")
        self.assertEqual(len(groups), 1)
        self.assertEqual([Path(p).name for p in groups[0]], ["one.mp4", "two.mp4"])

    def test_partial_hash_duplicates(self):
        groups = find_duplicates(find_video_files(self.root), hash_mode="partial")
        self.assertEqual(len(groups), 1)

    def test_same_size_different_content_not_duplicate(self):
        (self.root / "same-size.mp4").write_bytes(b"X" * (len(b"same-content") * 100))
        groups = find_duplicates(find_video_files(self.root), hash_mode="full")
        flat = [Path(p).name for g in groups for p in g]
        self.assertNotIn("same-size.mp4", flat)

    def test_invalid_hash_mode(self):
        with self.assertRaises(ValueError):
            find_duplicates([], hash_mode="md5-ish")


if __name__ == "__main__":
    unittest.main()
