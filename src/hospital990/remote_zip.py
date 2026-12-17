"""Read single members out of a large remote zip file with HTTP range requests.

The IRS publishes Form 990 e-file XML as zip files of 100 to 350 MB each. A zip's
table of contents sits at the end of the file, so one filing can be read with a
handful of small range requests instead of downloading the whole zip.
"""

from __future__ import annotations

import io
import urllib.request
import zipfile
from collections.abc import Callable

USER_AGENT = "hospital990/0.1 (research on public IRS filings)"

FetchRange = Callable[[int, int], bytes]
"""Return bytes [start, end] inclusive of the remote file."""


class RangeReader(io.RawIOBase):
    """Seekable, read-only file object backed by a range-fetch function."""

    def __init__(self, fetch_range: FetchRange, size: int) -> None:
        self._fetch = fetch_range
        self._size = size
        self._pos = 0
        self.requests = 0

    @property
    def size(self) -> int:
        return self._size

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            new = offset
        elif whence == io.SEEK_CUR:
            new = self._pos + offset
        elif whence == io.SEEK_END:
            new = self._size + offset
        else:
            raise ValueError(f"invalid whence: {whence}")
        if new < 0:
            raise ValueError("negative seek position")
        self._pos = new
        return new

    def readinto(self, buffer: bytearray | memoryview) -> int:  # type: ignore[override]
        want = len(buffer)
        if want == 0 or self._pos >= self._size:
            return 0
        end = min(self._pos + want, self._size) - 1
        data = self._fetch(self._pos, end)
        self.requests += 1
        n = len(data)
        buffer[:n] = data
        self._pos += n
        return n


def http_fetcher(url: str, timeout: float = 120.0) -> tuple[FetchRange, int]:
    """Return a range-fetch function for url and the remote file size."""
    head = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(head, timeout=timeout) as resp:
        size = int(resp.headers["Content-Length"])

    def fetch(start: int, end: int) -> bytes:
        req = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT, "Range": f"bytes={start}-{end}"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 206:
                raise OSError(f"expected HTTP 206 for range request, got {resp.status}: {url}")
            return resp.read()

    return fetch, size


def open_remote_zip(url: str) -> tuple[zipfile.ZipFile, RangeReader]:
    """Open a remote zip for member reads. Returns the zip and its reader (for request counts)."""
    fetch, size = http_fetcher(url)
    reader = RangeReader(fetch, size)
    return zipfile.ZipFile(io.BufferedReader(reader, buffer_size=1 << 16)), reader


def member_index(zf: zipfile.ZipFile) -> dict[str, str]:
    """Map IRS object ID to member name. Members look like 'BATCH/<object_id>_public.xml'."""
    out: dict[str, str] = {}
    for name in zf.namelist():
        base = name.rsplit("/", 1)[-1]
        if base.endswith(".xml"):
            out[base.split("_", 1)[0]] = name
    return out
