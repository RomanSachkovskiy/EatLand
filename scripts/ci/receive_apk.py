"""Wait for the immutable APK artifact in this run while the emulator is running."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import zipfile

from transfer import context, digest, verify


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path], timeout=30))


def receive(folder, provenance):
    run = provenance["run_id"]
    attempt = provenance["run_attempt"]
    name = f"apk-{run}-{attempt}"
    root = "repos/" + provenance["repository"] + "/actions"
    endpoint = f"{root}/runs/{run}"
    deadline = time.monotonic() + 1200
    while time.monotonic() < deadline:
        matches = api(f"{endpoint}/artifacts?name={name}")["artifacts"]
        matches = [a for a in matches if a["name"] == name]
        jobs = api(f"{endpoint}/attempts/{attempt}/jobs")["jobs"]
        if any(j["name"] == "android" and j["conclusion"] in ("failure", "cancelled", "skipped")
               for j in jobs):
            raise RuntimeError("APK producer did not finish successfully")
        # Artifact v4 names are immutable. Wait for the named producer upload
        # to succeed, even if an artifact is visible earlier.
        if matches and any(j["name"] == "android" and any(
                s["name"] == "Upload current debug APK" and s["conclusion"] == "success"
                for s in j["steps"]) for j in jobs):
            break
        time.sleep(5)
    else:
        raise TimeoutError("Current APK missing")
    item, = matches
    current = api(endpoint)
    # The runs endpoint reports the PR head, while checkout and the sealed
    # manifest both use GitHub's tested merge SHA and TREE.
    api_sha = os.environ.get("PR_HEAD") or provenance["sha"]
    if (item["name"] != name or item["expired"] or current["head_sha"] != api_sha
            or str(current["run_attempt"]) != attempt or str(current["id"]) != run):
        raise ValueError("Unexpected APK source")
    archive = folder / "transport.zip"
    with archive.open("xb") as target:
        subprocess.run(["gh", "api", f"{root}/artifacts/{item['id']}/zip"],
                       stdout=target, timeout=120, check=True)
    if "sha256:" + digest(archive) != item["digest"]:
        raise ValueError("Transport digest mismatch")
    with zipfile.ZipFile(archive) as payload:
        if sorted(payload.namelist()) != ["app-debug.apk", "manifest.json"]:
            raise ValueError("Unexpected APK archive layout")
        for entry in payload.infolist():
            if entry.file_size > 250 * 1024 * 1024:
                raise ValueError("Oversized payload")
            (folder / entry.filename).write_bytes(payload.read(entry))
    archive.unlink()
    expected = digest(folder / "manifest.json")
    verify(folder, "apk", provenance, expected)
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("received=" + expected, file=out)
    print("Verified current APK", digest(folder / "app-debug.apk"))


if __name__ == "__main__":
    receive(Path(sys.argv[1]), context("apk"))
