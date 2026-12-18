"""Bounded HTTPS downloads. Callers verify pinned hashes before extraction."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
import random
import re
import subprocess
import sys
import time


def delay(headers, attempt):
    final = re.split(r"(?m)^HTTP/", headers)[-1]
    match = re.search(r"(?im)^retry-after: *([^\r\n]+)", final)
    seconds = 0
    if match:
        value = match[1].strip()
        seconds = int(value) if value.isdecimal() else (
            parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
    if seconds > 90:
        raise TimeoutError("Retry-After exceeds budget")
    return max(2 ** attempt, seconds) + random.random()


def download(url, target):
    headers = target.with_suffix(".headers")
    for attempt in range(4):
        headers.write_text("")
        result = subprocess.run([
            "curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
            "--connect-timeout", "15", "--max-time", "240", "--dump-header", str(headers),
            "--output", str(target), "--write-out", "%{http_code} %{size_download} %{time_total}", url
        ], capture_output=True, text=True)
        status = result.stdout.split()[0] if result.stdout else "000"
        print(target.name, "attempt", attempt + 1, "curl", result.returncode,
              "HTTP bytes seconds", result.stdout, flush=True)
        if not result.returncode and status == "200":
            return
        if attempt == 3 or (result.returncode not in (6, 7, 18, 28, 52, 56)
                            and status not in ("408", "429", "500", "502", "503", "504")):
            raise RuntimeError("Download failed: " + target.name)
        time.sleep(delay(headers.read_text(encoding="latin1"), attempt))


if __name__ == "__main__":
    download(sys.argv[1], Path(sys.argv[2]))
