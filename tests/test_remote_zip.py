import io
import zipfile

import pytest

from hospital990.remote_zip import RangeReader, member_index


def _make_zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _reader_over(blob: bytes) -> RangeReader:
    def fetch(start: int, end: int) -> bytes:
        assert 0 <= start <= end < len(blob)
        return blob[start : end + 1]

    return RangeReader(fetch, len(blob))


def test_reads_one_member_without_reading_whole_file() -> None:
    filler = {f"BATCH_01A/{i:018d}_public.xml": bytes(20_000) for i in range(50)}
    target = b"<Return><EIN>141348692</EIN></Return>"
    blob = _make_zip(filler | {"BATCH_01A/202431369349304843_public.xml": target})
    reader = _reader_over(blob)
    zf = zipfile.ZipFile(io.BufferedReader(reader, buffer_size=4096))

    index = member_index(zf)
    assert zf.read(index["202431369349304843"]) == target
    assert len(index) == 51
    assert reader.requests < 20


def test_seek_and_read_match_bytesio() -> None:
    blob = bytes(range(256)) * 10
    reader = _reader_over(blob)
    reference = io.BytesIO(blob)
    for offset, whence in [(5, io.SEEK_SET), (10, io.SEEK_CUR), (-7, io.SEEK_END)]:
        assert reader.seek(offset, whence) == reference.seek(offset, whence)
        assert reader.read(13) == reference.read(13)


def test_read_past_end_returns_empty() -> None:
    reader = _reader_over(b"abc")
    reader.seek(0, io.SEEK_END)
    assert reader.read(10) == b""


def test_negative_seek_raises() -> None:
    with pytest.raises(ValueError):
        _reader_over(b"abc").seek(-1)


def _deflate64_zip(name: str, payload: bytes) -> bytes:
    """Build a zip whose one member uses Deflate64 (method 9)."""
    import struct
    import zlib

    import inflate64

    deflater = inflate64.Deflater()
    comp = deflater.deflate(payload) + deflater.flush()
    crc, fname = zlib.crc32(payload), name.encode()
    local = struct.pack(
        "<4s5H3L2H", b"PK\x03\x04", 20, 0, 9, 0, 0, crc, len(comp), len(payload), len(fname), 0
    )
    central = struct.pack(
        "<4s6H3L5H2L",
        b"PK\x01\x02",
        20,
        20,
        0,
        9,
        0,
        0,
        crc,
        len(comp),
        len(payload),
        len(fname),
        0,
        0,
        0,
        0,
        0,
        0,
    )
    body = local + fname + comp
    cd = central + fname
    end = struct.pack("<4s4H2LH", b"PK\x05\x06", 0, 0, 1, 1, len(cd), len(body), 0)
    return body + cd + end


def test_read_member_handles_deflate64() -> None:
    from hospital990.remote_zip import read_member

    payload = b"<Return><IRS990ScheduleH/></Return>" * 500
    blob = _deflate64_zip("2025_TEOS_XML_11B/202500000000000001_public.xml", payload)
    zf = zipfile.ZipFile(io.BufferedReader(_reader_over(blob), buffer_size=4096))
    name = zf.namelist()[0]
    assert zf.getinfo(name).compress_type == 9
    with pytest.raises(NotImplementedError):
        zf.read(name)
    assert read_member(zf, name) == payload


def test_read_member_passes_through_deflate() -> None:
    from hospital990.remote_zip import read_member

    blob = _make_zip({"a.xml": b"<x/>" * 100})
    zf = zipfile.ZipFile(io.BytesIO(blob))
    assert read_member(zf, "a.xml") == b"<x/>" * 100
