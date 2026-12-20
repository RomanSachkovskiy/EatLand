"""Bounded HTTPS downloads with a pinned digest required for HTTP/2 recovery."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time


def delay(headers, attempt, *, connect_failure=False):
    final = re.split(r"(?m)^HTTP/", headers)[-1]
    match = re.search(r"(?im)^retry-after: *([^\r\n]+)", final)
    seconds = 0
    if match:
        value = match[1].strip()
        try:
            if re.fullmatch(r"[0-9]+", value):
                digits = value.lstrip("0")
                seconds = 100 if len(digits) > 2 else int(digits or "0")
            else:
                seconds = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            seconds = 0
    if seconds > 90:
        raise TimeoutError("Retry-After exceeds budget")
    return max((4 if connect_failure else 1) * 2 ** attempt, seconds) + random.random()


def transport(url, target, *, allow_http2_recovery=False):
    headers = target.with_suffix(".headers")
    protocol = []
    for attempt in range(4):
        headers.write_text("")
        result = subprocess.run([
            "curl", "--disable", "-fsSL", *protocol, "--proto", "=https", "--proto-redir", "=https",
            "--connect-timeout", "15", "--max-time", "240", "--dump-header", str(headers),
            "--output", str(target), "--write-out", "%{http_code} %{size_download} %{time_total}", url
        ], capture_output=True, text=True)
        status = result.stdout.split()[0] if result.stdout else "000"
        print(target.name, "attempt", attempt + 1, "curl", result.returncode,
              "HTTP bytes seconds", result.stdout, flush=True)
        if not result.returncode and status == "200":
            return
        transient = (result.returncode in (6, 7, 18, 28, 52, 56)
                     or result.returncode == 92 and allow_http2_recovery
                     or result.returncode == 22 and status in ("408", "429", "500", "502", "503", "504"))
        if attempt == 3 or not transient:
            raise RuntimeError("Download failed: " + target.name)
        if result.returncode == 92:
            protocol = ["--http1.1"]
        time.sleep(delay(headers.read_text(encoding="latin1"), attempt,
                         connect_failure=result.returncode in (6, 7)))


def download(url, target, expected_sha256=None):
    if expected_sha256 is None:
        transport(url, target)
        return
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("Invalid pinned SHA-256")
    with tempfile.TemporaryDirectory(prefix=".download-", dir=target.parent) as folder:
        temporary = Path(folder) / target.name
        transport(url, temporary, allow_http2_recovery=True)
        with temporary.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected_sha256:
            raise ValueError("SHA-256 mismatch: " + target.name)
        temporary.replace(target)


if __name__ == "__main__":
    url, target, *checksum = sys.argv[1:]
    download(url, Path(target), *checksum)
