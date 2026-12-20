"""Summarize synthetic Android smoke state without publishing raw device data."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree


PACKAGE = "eatland.client"
EXPECTED = ("EatLand", "Backend unavailable")
MAX_XML = 1_048_576


def hierarchy(path):
    with path.open("rb") as stream:
        content = stream.read(MAX_XML + 1)
    if len(content) > MAX_XML:
        return "oversize-hierarchy"
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError:
        return "invalid-hierarchy"
    if root.tag != "hierarchy":
        return "invalid-hierarchy"
    visible = [node for node in root.iter("node") if node.get("package") == PACKAGE
               and node.get("bounds") not in (None, "[0,0][0,0]")]
    if not visible:
        return "no-visible-app-nodes"
    labels = {label.strip() for node in visible for attr in ("text", "content-desc")
              for label in node.get(attr, "").splitlines()}
    if set(EXPECTED) <= labels:
        return "pass"
    if EXPECTED[0] in labels:
        return "missing-backend-label"
    if EXPECTED[1] in labels:
        return "missing-title-label"
    return "missing-both-labels"


def dump_status(code, output):
    message = output.casefold()
    if code == 124:
        return "dump-timeout"
    if code == 137:
        return "dump-killed"
    if "could not get idle state" in message:
        return "dump-not-idle"
    if "null root node" in message:
        return "dump-null-root"
    if re.search(r"device(?: '[^']+')? (?:offline|not found)|no devices/emulators found", message):
        return "dump-device-unavailable"
    if code != 0:
        return "dump-command-failed"
    if re.search(r"(?m)^UI hier(?:archy|chary) dumped to: /data/local/tmp/eatland-smoke\.xml\s*$", output):
        return "dump-ok"
    return "dump-no-success-receipt"


def foreground(windows, field):
    current = re.search(rf"(?m)^\s*{field}=(.*)$", windows)
    if not current:
        return "unavailable"
    value = current[1].strip()
    if value == "null":
        return "none"
    if re.search(r"(?<![\w.])eatland\.client/", value):
        return "eatland"
    return "other"


def diagnostics(samples, windows, launched_pid, current_pid, pid_exit):
    has_pid = re.fullmatch(r"[0-9]+", current_pid) is not None
    process = "probe-failed" if pid_exit != 0 else (
        "absent" if not current_pid else "invalid-pid" if not has_pid else
        "unchanged" if launched_pid == current_pid else "changed")
    return {
        "samples": dict(sorted(Counter(samples).items())),
        "focused_window": foreground(windows, "mCurrentFocus"),
        "focused_application": foreground(windows, "mFocusedApp"),
        "process": process,
        "pid_at_launch": int(launched_pid),
        "pid_at_timeout": int(current_pid) if has_pid else None,
        "pid_probe_exit": pid_exit,
    }


if __name__ == "__main__":
    action, *args = sys.argv[1:]
    if action == "hierarchy":
        print(hierarchy(Path(args[0])))
    elif action == "dump":
        print(dump_status(int(args[0]), Path(args[1]).read_text(errors="replace")))
    elif action == "diagnostics":
        samples, windows, launched, current, pid_exit = args
        print(json.dumps(diagnostics(Path(samples).read_text().splitlines(),
                                     Path(windows).read_text(errors="replace"),
                                     launched, current, int(pid_exit)), sort_keys=True))
    else:
        sys.exit(2)
