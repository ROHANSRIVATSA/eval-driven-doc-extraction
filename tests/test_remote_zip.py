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
