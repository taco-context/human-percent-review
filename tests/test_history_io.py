from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import history_io


ROW = b'{"user":"test"}\n'
# One frame containing ROW with a content checksum.
FRAME = bytes.fromhex("28b52ffd04588100007b2275736572223a2274657374227d0ab47c59f8")


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "sample.jsonl.zst"

    def test_plain(self):
        path = self.path.with_suffix("")
        path.write_bytes(ROW)
        with history_io.open_history(path) as stream:
            self.assertEqual(stream.readline(), ROW)

    def test_missing_backend(self):
        self.path.write_bytes(FRAME)
        with patch.multiple(history_io, zstd=None, zstandard=None), patch("shutil.which", return_value=None):
            with self.assertRaises(OSError):
                with history_io.open_history(self.path) as stream:
                    stream.read()

    def check_backend(self):
        self.path.write_bytes(FRAME * 100)
        with history_io.open_history(self.path) as stream:
            self.assertEqual(stream.readline(5), ROW[:5])
            self.assertEqual(stream.readline(), ROW[5:])
            self.assertEqual(list(stream), [ROW] * 99)
        for bad in (b"", ROW, FRAME + FRAME[:-1], FRAME[:-1] + b"\x00"):
            with self.subTest(data=bad), self.assertRaises(OSError):
                self.path.write_bytes(bad)
                with history_io.open_history(self.path) as stream:
                    stream.read()

    @unittest.skipUnless(history_io.zstd, "compression.zstd unavailable")
    def test_stdlib(self):
        self.check_backend()

    @unittest.skipUnless(history_io.zstandard, "zstandard unavailable")
    def test_zstandard(self):
        with patch.object(history_io, "zstd", None):
            self.check_backend()

    @unittest.skipUnless(shutil.which("zstd"), "zstd CLI unavailable")
    def test_cli(self):
        with patch.multiple(history_io, zstd=None, zstandard=None):
            self.check_backend()

    @unittest.skipUnless(shutil.which("zstd"), "zstd CLI unavailable")
    def test_cli_early_exit(self):
        self.path.write_bytes(FRAME * 200000)
        code = """
import history_io
import sys
history_io.zstd = history_io.zstandard = None
with history_io.open_history(sys.argv[1]) as stream:
    assert stream.readline() == b'{"user":"test"}\\n'
"""
        subprocess.run([sys.executable, "-c", code, self.path], cwd=SCRIPTS,
                       check=True, timeout=10)
