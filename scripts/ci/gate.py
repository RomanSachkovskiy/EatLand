"""One mandatory result for this run including the APK consumed by the device."""
from datetime import datetime
import json
import os
import re
from pathlib import Path

from transfer import FILES, PRODUCER, VARIANT, apk_name, context, digest, read_json

JOBS = {"public-tree", "android", "web", "telegram", "runtime", "audit"}


def validate(jobs):
    if set(jobs) != JOBS or any(job["result"] != "success" for job in jobs.values()):
        raise ValueError("Missing or unsuccessful required job")
    sent = jobs["android"]["outputs"]["apk"]
    if not sent or sent != jobs["runtime"]["outputs"]["received"]:
        raise ValueError("Runtime did not consume the producer APK")


def products(env):
    ids = set()
    for name in ("android", "web", "telegram"):
        checksum = env[name.upper() + "_PRODUCT"]
        artifact = env[name.upper() + "_ID"]
        if not re.fullmatch("[0-9a-f]{64}", checksum) or not re.fullmatch("[1-9][0-9]*", artifact) or artifact in ids:
            raise ValueError("Missing or invalid upload receipt")
        ids.add(artifact)
        yield f"{name} artifact {artifact} SHA-256 `{checksum}`"


RUNTIME_CHECKS = {
    "emulator-process-and-adb", "android-boot-complete", "apk-identity-and-permissions",
    "apk-installed-with-expected-package", "activity-and-app-process",
    "visible-shell-and-unavailable-backend", "process-stable-no-crash-or-anr", "cleanup",
}
AUDIT_SCRIPT = Path(__file__).with_name("audit-dependencies.py")
INVENTORY = Path(__file__).resolve().parents[2] / "docs/third-party/DEPENDENCIES.md"


def unique_pairs(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate evidence field")
    return result


def fields(path):
    return unique_pairs([tuple(line.split("=", 1)) for line in path.read_text().splitlines()])


def check_sums(directory):
    expected = []
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.is_symlink():
            raise ValueError("Unexpected evidence entry")
        if path.name != "SHA256SUMS":
            expected.append(f"{digest(path)}  ./{path.name}")
    recorded = (directory / "SHA256SUMS").read_text().splitlines()
    if not expected or len(recorded) != len(expected) or set(recorded) != set(expected):
        raise ValueError("Incomplete or corrupt evidence manifest")


def runtime_evidence(folder, current, sent, android_receipt):
    checks = (folder / "checks.tsv").read_text().splitlines()
    if len(checks) != len(RUNTIME_CHECKS) or set(checks) != {f"{check}\tPASS" for check in RUNTIME_CHECKS}:
        raise ValueError("Wrong Android assertion set")
    expected = dict(stage="complete", exit="0", scenarios="1", checks_passed="8",
                    boot_timeout_seconds="240", ui_timeout_seconds="75", observation_seconds="15")
    execution = fields(folder / "execution.txt")
    elapsed = execution.pop("observed_nanoseconds")
    if execution != expected or not elapsed.isdecimal() or int(elapsed) < 15_000_000_000:
        raise ValueError("Android runtime did not complete its observation")
    texts = {
        "result.txt": "PASS\n",
        "logcat-summary.txt": "".join(f"{key}: 0 matching lines\n" for key in
                                       ("am_crash", "am_anr", "crash_buffer")),
        "install.txt": "install_exit=0\nSuccess\n",
        "ui.txt": "EatLand\nBackend unavailable\n",
    }
    for name, value in texts.items():
        if (folder / name).read_text() != value:
            raise ValueError(f"Wrong Android evidence in {name}")
    launch = (folder / "launch.txt").read_text().splitlines()
    if launch[:2] != ["launch_exit=0", "Status: ok"] or len(launch) != 3 or launch[2] not in {
        "Activity: eatland.client/.MainActivity", "Activity: eatland.client/eatland.client.MainActivity",
    }:
        raise ValueError("Wrong launched activity")
    identity = (folder / "apk-identity.txt").read_text().splitlines()
    if identity[:2] != ["eatland.client", "eatland.client.MainActivity"] or identity[2:] not in (
        ["android.permission.INTERNET"],
        ["android.permission.INTERNET", "eatland.client.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"],
    ):
        raise ValueError("Wrong Android package or permissions")
    path = folder / "apk-manifest.json"
    if digest(path) != sent:
        raise ValueError("Runtime evidence differs from producer")
    record = read_json(path)
    name = apk_name(current)
    files = record.pop("files")
    size = record.pop("apk_bytes")
    if (record != current or type(size) is not int or size <= 0 or set(files) != {name}
            or not re.fullmatch("[0-9a-f]{64}", files[name])):
        raise ValueError("Wrong APK metadata")
    checksum, installed = (folder / "apk.sha256").read_text().strip().split("  ")
    if checksum != files[name] or Path(installed).name != name:
        raise ValueError("Wrong installed APK identity")
    expected_receipt = dict(android_receipt, name=f"eatland-android-{current['run_id']}-{current['run_attempt']}")
    if read_json(folder / "apk-transport.json") != expected_receipt:
        raise ValueError("Installed APK was taken from a different uploaded ZIP")
    return size


def audit_evidence(folder, current, graph_seals, inventory):
    import runpy
    audit = runpy.run_path(str(AUDIT_SCRIPT))
    for kind in ("android", "telegram", "pub"):
        path = folder / (kind + ".json")
        if digest(path) != graph_seals[kind]:
            raise ValueError("Audit graph differs from its producer")
        record = read_json(path)
        provenance = {key: value for key, value in current.items() if key not in VARIANT}
        expected = dict(provenance, kind=kind, producer=PRODUCER[kind],
                        files={name: digest(folder / name) for name in FILES[kind]})
        if record != expected:
            raise ValueError("Unbound audit graph")
    dependencies = audit["read_graphs"]([folder / name for name in FILES["pub"]],
                                        [folder / FILES[kind][0] for kind in ("android", "telegram")])
    audit["verify_inventory"](inventory, dependencies)
    queries = [dict(ecosystem=ecosystem, name=name, version=version)
               for ecosystem, name, version in dependencies]
    report = read_json(folder / "osv.json")
    expected = dict(status="clear", source=audit["OSV_URL"], error=None, findings=0,
                    incomplete_count=0, query_count=len(queries), response_count=len(queries),
                    batches_requested=(len(queries) + 99) // 100)
    for key, value in expected.items():
        if type(report[key]) is not type(value) or report[key] != value:
            raise ValueError("Incomplete or contradictory OSV evidence")
    if report["queries"] != queries or report["responses"] != [dict(q, advisories=[]) for q in queries]:
        raise ValueError("OSV evidence differs from the resolved inventory")
    started, finished = (datetime.fromisoformat(report[k]) for k in ("started_utc", "finished_utc"))
    if started.utcoffset() is None or finished.utcoffset() is None or started > finished:
        raise ValueError("Invalid OSV interval")


def evidence(root, current, sent, graph_seals, event, android_receipt, inventory=INVENTORY):
    binding = {key: current[source] for key, source in
               (("sha", "sha"), ("tree", "tree"), ("run", "run_id"), ("attempt", "run_attempt"))}
    for lane in ("runtime", "audit"):
        folder = root / lane
        check_sums(folder)
        provenance = fields(folder / "provenance.txt")
        if any(provenance[key] != value for key, value in dict(binding, event=event).items()):
            raise ValueError("Evidence from another build")
        if lane == "runtime":
            if (provenance.get("arch") != "x86_64" or provenance.get("runner") != "Linux"
                    or not provenance.get("image_os") or not provenance.get("image_version")):
                raise ValueError("Wrong runtime platform")
            kvm = (folder / "kvm.txt").read_text().splitlines()
            if "KVM character device accessible to runner user." not in kvm or "0" not in kvm:
                raise ValueError("Missing successful KVM probe")
            if not (folder / "versions.txt").stat().st_size:
                raise ValueError("Missing runtime tool versions")
    size = runtime_evidence(root / "runtime", current, sent, android_receipt)
    audit_evidence(root / "audit", current, graph_seals, inventory)
    return size


if __name__ == "__main__":
    jobs = {name: dict(result=os.environ[name.upper().replace("-", "_") + "_RESULT"])
            for name in JOBS}
    jobs["android"]["outputs"] = dict(apk=os.environ["SENT"])
    jobs["runtime"]["outputs"] = dict(received=os.environ["RECEIVED"])
    validate(jobs)
    graph_seals = {kind: os.environ[kind.upper() + "_GRAPH"] for kind in ("android", "telegram", "pub")}
    size = evidence(Path(os.environ["RUNNER_TEMP"]) / "proof", context("apk"), os.environ["SENT"],
                    graph_seals, os.environ["GITHUB_EVENT_NAME"],
                    dict(id=os.environ["ANDROID_ID"], sha256=os.environ["ANDROID_PRODUCT"]))
    lines = list(products(os.environ))
    lines.extend(f"{kind} graph manifest SHA-256 `{seal}`" for kind, seal in graph_seals.items())
    lines.append(f"Universal debug APK {size} bytes, tested on x86_64")
    if size > 70000000:
        lines.append("PARTIAL — APK exceeds 70,000,000 bytes. Owner review required.")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
        print("Full checks completed for", os.environ["GITHUB_SHA"], file=summary)
        for line in lines:
            print("-", line, file=summary)
