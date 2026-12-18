"""Small public UTF-8 trees over Actions outputs. No archive extraction."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import re
import zlib

LIMIT = 110000  # 110,000 ASCII bytes below Linux MAX_ARG_STRLEN on 4 KiB pages.
RAW_LIMIT = 4_000_000  # Reject a compressed bomb before materializing any files.


def unique_files(pairs):
    files = dict(pairs)
    if len(files) != len(pairs):
        raise ValueError("Duplicate output path")
    return files


def pack(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Invalid source directory")
    paths = sorted(root.rglob("*"))
    if any(p.is_symlink() for p in paths):
        raise ValueError("Unexpected link")
    files = {p.relative_to(root).as_posix(): p.read_bytes().decode() for p in paths if p.is_file()}
    raw = json.dumps(files, ensure_ascii=False).encode()
    encoded = base64.b64encode(zlib.compress(raw, 9)).decode()
    if not files or len(encoded) > LIMIT or len(raw) > RAW_LIMIT:
        raise ValueError("Empty or oversized job output")
    return encoded


def unpack(root, encoded, checksum):
    if not encoded or len(encoded) > LIMIT or hashlib.sha256(encoded.encode()).hexdigest() != checksum:
        raise ValueError("Invalid job output")
    stream = zlib.decompressobj()
    raw = stream.decompress(base64.b64decode(encoded, validate=True), RAW_LIMIT + 1)
    if len(raw) > RAW_LIMIT or not stream.eof or stream.unused_data or stream.unconsumed_tail:
        raise ValueError("Invalid compressed tree")
    files = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_files)
    if not files or not isinstance(files, dict):
        raise ValueError("Missing files")
    for name, value in files.items():
        path = Path(name)
        if (not name or name == "." or path.is_absolute() or ".." in path.parts
                or path.as_posix() != name or re.search(r"[\\\x00-\x1f\x7f]", name)
                or any(parent.as_posix() in files for parent in path.parents)
                or not isinstance(value, str)):
            raise ValueError("Invalid output file")
        value.encode("utf-8")
    root.mkdir(parents=True)
    for name, value in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out:
            out.write(value.encode())


if __name__ == "__main__":
    action, directory = sys.argv[1:]
    if action == "pack":
        data = pack(Path(directory))
        print("Job output bytes", len(data))
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("payload=" + data, file=out)
            print("checksum=" + hashlib.sha256(data.encode()).hexdigest(), file=out)
    elif action == "unpack":
        unpack(Path(directory), os.environ["PAYLOAD"], os.environ["CHECKSUM"])
    else:
        sys.exit(2)
