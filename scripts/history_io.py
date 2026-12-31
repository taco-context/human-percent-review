"""Stream plain and Zstandard-compressed history as binary input."""

from contextlib import closing, contextmanager
import io
from pathlib import Path
import shutil
import subprocess

try:
    from compression import zstd
except ImportError:
    zstd = None

try:
    import zstandard
except ImportError:
    zstandard = None


class _ChunkReader(io.RawIOBase):
    """Give decompressed chunks buffered readline(size) and iteration."""

    def __init__(self, chunks):
        self.chunks = chunks
        self.pending = memoryview(b"")

    def readable(self):
        return True

    def readinto(self, buffer):
        while not self.pending:
            chunk = next(self.chunks, None)
            if chunk is None:
                return 0
            self.pending = memoryview(chunk)
        size = min(len(buffer), len(self.pending))
        buffer[:size] = self.pending[:size]
        self.pending = self.pending[size:]
        return size


def _frames(source):
    # zstandard.stream_reader can silently accept a truncated final frame.
    decoder = zstandard.ZstdDecompressor()
    frame = None
    while data := source.read(1024):
        while data:
            if frame is None or frame.eof:
                frame = decoder.decompressobj()
            try:
                yield frame.decompress(data)
            except zstandard.ZstdError as error:
                raise OSError(str(error)) from error
            data = frame.unused_data
    if frame is None or not frame.eof:
        raise OSError("Incomplete Zstandard frame")


def _cli(source):
    executable = shutil.which("zstd")
    if not executable:
        raise OSError("Reading .zst requires compression.zstd, zstandard or the zstd CLI")
    with subprocess.Popen([executable, "-dq", "-c"], stdin=source,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        try:
            while data := process.stdout.read1(65536):
                yield data
            if process.wait():
                raise OSError("zstd decompression failed")
        finally:
            # A caller may stop before EOF with the child blocked on stdout.
            if process.poll() is None:
                process.kill()


@contextmanager
def open_history(path):
    path = Path(path)
    with path.open("rb") as source:
        if path.suffix != ".zst":
            yield source
        elif zstd is not None:
            try:
                if not source.peek(1):
                    raise OSError("Empty Zstandard input")
                with zstd.open(source, "rb") as stream:
                    yield stream
            except (EOFError, zstd.ZstdError) as error:
                raise OSError(str(error)) from error
        else:
            chunks = _frames(source) if zstandard else _cli(source)
            with closing(chunks), io.BufferedReader(_ChunkReader(chunks)) as stream:
                yield stream
