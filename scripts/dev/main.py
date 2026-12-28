"""Run trusted local checks against an uncommitted Git tree."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time

from doctor import doctor
from tools import CACHE, SDK, digest, pins


def git(*args, **kwargs):
    return subprocess.check_output(["git", *args], text=True, **kwargs).rstrip("\n")


def snapshot(index, head):
    env = dict(os.environ, GIT_INDEX_FILE=str(index))
    if git("ls-files", "-u"):
        raise ValueError("Unmerged paths")
    git("read-tree", head, env=env)
    git("add", "-A", "--", ".", env=env)
    return git("write-tree", env=env)


def save(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")


def scope(files):
    def key(paths):
        encoded = json.dumps([(p, files[p]) for p in sorted(paths)]).encode()
        return hashlib.sha256(b"linux-x86_64-v1" + encoded).hexdigest()

    config = [p for p in files if p.startswith(("contracts/", "scripts/", ".github/"))]
    common = [p for p in config if not p.startswith("scripts/tests/")]
    return {name: key(common + [p for p in files if p.startswith(prefix) and
                                 p.endswith((".lockfile", ".xml", ".properties", ".jar", ".kts", ".lock", ".yaml"))])
            for name, prefix in [("pub", "apps/eatland/"), ("android", "apps/eatland/android/"),
                                 ("telegram", "apps/telegram/")]}


def execute(profile, tmp, runtime):
    start = time.monotonic()
    def archive_bytes():
        return sum(p.stat().st_size for p in (CACHE / "archives").glob("*") if p.is_file())
    initial_bytes = archive_bytes()
    head = git("rev-parse", "HEAD")
    base = git("rev-parse", "origin/main")
    state = git("--no-optional-locks", "status", "--porcelain=v1", "-uall")
    index = tmp / "index"
    tree = snapshot(index, head)
    src = tmp / "src"
    src.mkdir()
    out = Path("artifacts/preflight").resolve() / (profile + "-" + tree[:12] + "-" + str(time.time_ns()))
    for folder in ("android", "web", "telegram", "dependency-evidence", "runtime-evidence", "test-results"):
        (out / folder).mkdir(parents=True)
    env = dict(os.environ, GIT_INDEX_FILE=str(index))
    results = {}
    report = dict(profile=profile, base=base, head=head, tree=tree, changes=state.splitlines(),
                  timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(), checks=results)
    print("TREE", tree, "Evidence", out, flush=True)

    def test(name, cmd, *, cwd=src, environment=None, enabled=True):
        before = time.monotonic()
        status = "BLOCKED"
        if enabled:
            try:
                code = subprocess.run(cmd, cwd=cwd, env=environment).returncode
                status = "PASS" if code == 0 else "FAIL"
            except OSError as error:
                print(name, type(error).__name__)
        results[name] = dict(status=status, seconds=round(time.monotonic() - before, 3))
        print(name, status, flush=True)
        return status == "PASS"

    test("base", ["git", "merge-base", "--is-ancestor", base, head], cwd=".")
    test("diff", ["git", "diff", "--check", base, tree], cwd=".")
    public = test("public", ["python3", "scripts/check_public.py"], cwd=".", environment=env)
    files = {}
    if public:
        git("checkout-index", "--all", "--prefix=" + str(src) + "/", env=env)
        files = {str(p.relative_to(src)): digest(p) for p in src.rglob("*") if p.is_file()}
        save(out / "inputs.json", files)
        keys = scope(files)
        report["cache_keys"] = keys
        os.environ.update(GRADLE_USER_HOME=str(CACHE / "gradle"), PUB_CACHE=str(CACHE / "pub"),
                          RUNNER_TEMP=str(tmp), OUT=str(out), TREE=tree, PROFILE=profile,
                          EATLAND_DEBUG_KEYSTORE=str(tmp / "debug.keystore"), EATLAND_COMPRESS_JNI="true")
        test("contract", ["python3", "scripts/check_contract.py", "contracts/1.0.0"])
        for suite in ("tests", "verification"):
            test(suite, ["python3", "-m", "unittest", "discover", "-s", "scripts/" + suite, "-v"])
        test("retention", ["python3", "scripts/verification/retention_scenarios.py"])
    trusted = public and results["base"]["status"] == "PASS" and os.environ["EATLAND_BOUND"] == "no"
    os.environ.update(GRADLE_USER_HOME=str(CACHE / "gradle"), PUB_CACHE=str(CACHE / "pub"))
    if profile in ("cold", "setup"):
        test("install", ["python3", "scripts/dev/tools.py"] + (["--runtime"] if runtime else []),
             enabled=trusted)
    matrix = doctor(False, run_tools=profile != "offline")
    save(out / "tool-versions.json", matrix)
    save(out / "environment.json", {key: matrix[key] for key in ("host", "RAM bytes", "disk bytes", "unsigned", "KVM")})
    report["environment_sha256"] = digest(out / "tool-versions.json")
    os.environ["EATLAND_GENERATOR_JAR"] = str(CACHE / "openapi-generator.jar")
    def installed(*names):
        return all(matrix["installed/" + name]["status"] == "PASS" for name in names)

    ok = trusted and installed("java", "generator")
    prefix = []
    if profile == "offline":
        prefix = ["unshare", "--user", "--map-current-user", "--keep-caps", "--net", "bash", "-ec",
                  'ip link set lo up; exec "$@"', "offline"]
        ok = test("network isolation", prefix + ["true"], enabled=ok)
        if ok:
            init = CACHE / "gradle/init.d"
            init.mkdir(parents=True, exist_ok=True)
            (init / "eatland-offline.gradle").write_text(
                "if (System.getenv('PROFILE') == 'offline') gradle.startParameter.offline = true\n")

    def lane(name, allow=True):
        return test(name, prefix + ["bash", "scripts/dev/lane.sh", name], enabled=ok and allow)

    if profile == "offline":
        for key in ("android", "telegram", "pub"):
            receipt = CACHE / "receipts" / key / keys[key] if public else None
            if not receipt or not receipt.is_file():
                results["warm " + key] = dict(status="BLOCKED")
                ok = False
    generated = lane("generate")
    configured = lane("configure", installed("flutter"))
    dart = lane("sdk", generated and configured)
    deps = lane("dependencies", dart)
    test("flutter", prefix + ["bash", "scripts/dev/lane.sh", "tests"], enabled=deps)
    if profile != "quick":
        android = lane("android", deps and installed("platforms", "build-tools", "cmdline-tools", "ndk", "platform-tools"))
        if profile in ("full", "runtime", "cold") or runtime:
            accelerated = all(matrix[key]["status"] == "PASS" for key in
                              ("KVM", "acceleration", "installed/system-images", "emulator"))
            lane("runtime", android and accelerated)
        if profile != "runtime":
            lane("split", android)
            lane("web", deps)
            telegram = lane("telegram", generated)
            graph = lane("graph", android and telegram)
            if graph and profile != "offline":
                for key in ("android", "telegram", "pub"):
                    receipt = CACHE / "receipts" / key / keys[key]
                    receipt.parent.mkdir(parents=True, exist_ok=True)
                    receipt.write_text(tree + "\n")
            if profile in ("full", "cold"):
                lane("audit", graph)
    for check in ("audit", "runtime", "android", "split", "web", "telegram", "graph", "physical ARM", "Backup", "D2D", "16 KiB runtime"):
        results.setdefault(check, dict(status="NOT_TESTED"))
    if public:
        changed = [p for p, sha in files.items() if not (src / p).is_file() or digest(src / p) != sha]
        results["source integrity"] = dict(status="FAIL" if changed else "PASS", paths=changed)
    unchanged = head == git("rev-parse", "HEAD") and tree == snapshot(index, head)
    results["candidate"] = dict(status="PASS" if unchanged else "FAIL")
    report.update(seconds=round(time.monotonic() - start, 3),
                  max_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                  archive_growth_bytes=archive_bytes() - initial_bytes,
                  cache_bytes=int(subprocess.check_output(["du", "-sb", CACHE]).split()[0]),
                  artifacts={str(p.relative_to(out)): dict(bytes=p.stat().st_size, sha256=digest(p))
                             for p in out.rglob("*") if p.suffix in (".apk", ".zip")})
    statuses = {v["status"] for v in results.values()}
    code = 1 if "FAIL" in statuses else 3 if "BLOCKED" in statuses else 0
    report["status"] = {0: "PASS", 1: "FAIL", 3: "BLOCKED"}[code]
    save(out / "test-results/checks.json", results)
    print(report["status"], "elapsed", report["seconds"], flush=True)
    save(out / "preflight-summary.json", report)
    (out / "SHA256SUMS").write_text("".join(f"{digest(p)}  {p.relative_to(out)}\n"
                                          for p in sorted(out.rglob("*")) if p.is_file()))
    return code


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["doctor", "setup", "preflight", "verify"])
    parser.add_argument("profile", choices=["quick", "full", "runtime", "cold", "offline"], nargs="?", default="full")
    parser.add_argument("--runtime", action="store_true")
    parser.add_argument("--report")
    args = parser.parse_args()
    profile = args.profile if args.command == "preflight" else args.command
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / "lock").open("a") as lock, tempfile.TemporaryDirectory(dir=CACHE) as folder:
        fcntl.flock(lock, fcntl.LOCK_EX)
        tmp = Path(folder)
        if profile == "cold" and "EATLAND_COLD_CHILD" not in os.environ:
            os.environ["EATLAND_COLD_CHILD"] = "1"
            os.environ["EATLAND_CACHE"] = str(tmp / "empty")
            return subprocess.call([sys.executable, __file__, "preflight", "cold"])
        home = tmp / "home"
        home.mkdir()
        os.environ.update(HOME=str(home), ANDROID_USER_HOME=str(home / ".android"),
                          JAVA_HOME=str(CACHE / "java"), ANDROID_HOME=str(SDK), ANDROID_SDK_ROOT=str(SDK),
                          npm_config_cache=str(CACHE / "npm"), FLUTTER_SUPPRESS_ANALYTICS="true",
                          PATH=os.pathsep.join(map(str, [CACHE / "java/bin", CACHE / "flutter/bin",
                              SDK / "cmdline-tools/19.0/bin", SDK / "platform-tools", SDK / "emulator", os.environ["PATH"]])))
        if profile == "verify":
            path = Path(args.report).resolve()
            data = json.loads((path / "preflight-summary.json").read_text())
            subprocess.run(["sha256sum", "--check", "--strict", "SHA256SUMS"], cwd=path, check=True)
            head = git("rev-parse", "HEAD")
            if (data["base"], data["head"], data["tree"]) != (git("rev-parse", "origin/main"), head,
                                                             snapshot(tmp / "index", head)):
                sys.exit("Stale preflight candidate")
            print(data["profile"], data["tree"], data["status"])
            return 0 if data["status"] == "PASS" else 3
        if profile == "doctor":
            os.environ["GRADLE_USER_HOME"] = str(CACHE / "gradle")
            matrix = doctor()
            print(json.dumps(matrix, indent=2))
            return 3 if any(v["status"] in ("FAIL", "BLOCKED") for v in matrix.values()) else 0
        return execute(profile, tmp, args.runtime or profile == "cold")


if __name__ == "__main__":
    sys.exit(main())
