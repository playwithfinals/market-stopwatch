import hashlib
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
from conftest import make_zip

from stopwatch.fetch import ChecksumError, fetch_one, parse_checksum, sha256_file


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):  # keep test output clean
        pass


@pytest.fixture
def server(tmp_path):
    """A local file server pretending to be data.binance.vision (TOY content)."""
    root = tmp_path / "srv"
    root.mkdir()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield root, f"http://127.0.0.1:{httpd.server_address[1]}/"
    httpd.shutdown()


def _publish(root, rel, good=True):
    z = make_zip(root / rel, "1,2,3\n")
    digest = sha256_file(z) if good else hashlib.sha256(b"other").hexdigest()
    (root / (rel + ".CHECKSUM")).write_text(f"{digest}  {z.name}\n")
    return digest


def test_parse_checksum_formats():
    d = "a" * 64
    assert parse_checksum(f"{d}  file.zip\n") == (d, "file.zip")
    assert parse_checksum(f"{d.upper()} *file.zip") == (d, "file.zip")
    with pytest.raises(ChecksumError):
        parse_checksum("not-a-hash file.zip")


def test_download_verify_cache_and_manifest(server, tmp_path):
    root, url = server
    digest = _publish(root, "data/x/f.zip")
    out = tmp_path / "out"
    r1 = fetch_one("data/x/f.zip", out, base_url=url)
    assert (r1.status, r1.sha256) == ("downloaded", digest)
    assert fetch_one("data/x/f.zip", out, base_url=url).status == "cached"
    lines = (out / "manifest.jsonl").read_text().strip().splitlines()
    assert len(lines) == 1 and digest in lines[0]


def test_corrupted_download_is_rejected_and_not_kept(server, tmp_path):
    root, url = server
    _publish(root, "data/x/bad.zip", good=False)
    out = tmp_path / "out"
    with pytest.raises(ChecksumError):
        fetch_one("data/x/bad.zip", out, base_url=url)
    assert not (out / "data/x/bad.zip").exists()


def test_missing_file_is_reported_not_crashed(server, tmp_path):
    _, url = server
    assert fetch_one("data/x/none.zip", tmp_path / "out", base_url=url).status == "missing"
