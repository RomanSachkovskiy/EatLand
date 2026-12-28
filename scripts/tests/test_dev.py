import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/dev"))
import tools
from main import scope, snapshot
from workload import run


class DevTests(unittest.TestCase):
    def test_pins(self):
        specs = tools.pins()
        self.assertEqual(len(specs), 10)
        self.assertIn(specs["generator"][1], (ROOT / "scripts/generate-sdks").read_text())
        for part in ("flutter", "platforms", "build-tools", "cmdline-tools"):
            self.assertIn(specs[part][1], (ROOT / ".github/workflows/storage.yml").read_text())

    def test_reuse_and_local_repair(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(tools, "CACHE", Path(tmp)):
            archive = Path(tmp) / "archives"
            archive.mkdir()
            sample = archive / "sample"
            sample.write_bytes(b"synthetic")
            sha = tools.digest(sample)
            sample.rename(archive / sha)
            dest = Path(tmp) / "fixture"
            args = ("generator", "unused", sha, dest)
            with patch.object(tools, "download", side_effect=AssertionError):
                tools.install(*args)
                before = dest.stat().st_ino
                tools.install(*args)
                self.assertEqual(before, dest.stat().st_ino)
                dest.write_bytes(b"modified")
                self.assertFalse(tools.ready("generator", sha, dest))
                tools.install(*args)
                self.assertEqual(tools.digest(dest), sha)
                self.assertEqual(len(list(Path(tmp).glob("quarantine-*"))), 1)

    def test_snapshot_preserves_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path.cwd()
            try:
                os.chdir(tmp)
                subprocess.run(["git", "init", "-q"], check=True)
                Path("sample").write_text("staged")
                subprocess.run(["git", "add", "sample"], check=True)
                index = Path(".git/index")
                before = index.read_bytes()
                tree = subprocess.check_output(["git", "mktree"], input=b"").decode().strip()
                alternate = Path(".git/temporary-index")
                a = snapshot(alternate, tree)
                Path("sample").write_text("edit")
                b = snapshot(alternate, tree)
                Path("extra").touch()
                c = snapshot(alternate, tree)
                self.assertEqual(len({a, b, c}), 3)
                self.assertEqual(before, index.read_bytes())
            finally:
                os.chdir(old)

    def test_cache_scope(self):
        app = "apps/eatland/lib/main.dart"
        files = {app: "a"}
        keys = scope(files)
        files[app] = "b"
        self.assertEqual(keys, scope(files))
        files["apps/telegram/gradle.lockfile"] = "lock"
        self.assertNotEqual(keys["telegram"], scope(files)["telegram"])
        self.assertEqual(keys["pub"], scope(files)["pub"])
        files["contracts/1.0.0/openapi.json"] = "contract"
        self.assertNotEqual(keys["pub"], scope(files)["pub"])

    def test_loopback_fixture(self):
        code = ("import json,os,urllib.request; "
                "data=json.load(urllib.request.urlopen(os.environ['EATLAND_FIXTURE'],timeout=3)); "
                "assert len(data)==100 and data[-1]['name']=='sample-99'")
        self.assertEqual(run(100, [sys.executable, "-c", code]), 0)
        with self.assertRaises(ValueError):
            run(1, ["unused"])
