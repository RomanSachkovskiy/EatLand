import base64
import hashlib
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import check_contract as contract
import check_public as public

loader = SourceFileLoader("eatland_signing", str(SCRIPTS / "git-eatland"))
spec = spec_from_loader(loader.name, loader)
signing = module_from_spec(spec)
sys.modules[loader.name] = signing
loader.exec_module(signing)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.document = {
            "openapi": "3.0.3", "info": {"version": "1.0.0", "title": "Synthetic"},
            "paths": {path: {"get": {"responses": {"200": {"description": "OK"}}}}
                      for path in contract.PATHS},
        }
        self.job = self.document["paths"]["/api/v1/products/eatland/planning-jobs/{id}"]
        self.job["parameters"] = [{"name": "id", "in": "path", "required": True,
                                   "schema": {"type": "string", "format": "uuid"}}]

    def test_exact_surface(self):
        contract.inspect_schema(self.document)

    def test_admin_route(self):
        self.document["paths"]["/admin"] = {}
        with self.assertRaisesRegex(ValueError, "path"):
            contract.inspect_schema(self.document)

    def test_extra_method(self):
        self.job["post"] = self.job["get"]
        with self.assertRaisesRegex(ValueError, "HTTP method"):
            contract.inspect_schema(self.document)

    def test_closed_schema(self):
        self.document["components"] = {"schemas": {"AdminRecord": {"type": "object"}}}
        with self.assertRaisesRegex(ValueError, "closed component"):
            contract.inspect_schema(self.document)

    def test_internal_url(self):
        self.document["info"]["description"] = "https://" + "backend.internal"
        with self.assertRaisesRegex(ValueError, "unapproved URL"):
            contract.inspect_schema(self.document)

    def test_bad_reference(self):
        self.job["get"]["responses"]["200"] = {"$ref": "#/components/responses/Missing"}
        with self.assertRaisesRegex(ValueError, "unresolved"):
            contract.inspect_schema(self.document)

    def test_digest_substitution(self):
        files = {
            "openapi.json": json.dumps(self.document).encode(),
            "README.md": b"synthetic transfer\n",
            "auth-providers.json": b"{}",
            "planning-job.json": b"{}",
        }
        approved = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
        files["manifest.json"] = json.dumps({
            "contractVersion": "1.0.0", "generator": contract.GENERATOR, "files": approved,
        }).encode()
        approved["manifest.json"] = hashlib.sha256(files["manifest.json"]).hexdigest()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            for name, data in files.items():
                (path / name).write_bytes(data)
            self.assertEqual(contract.verify(path, approved), files)
            for name in ("openapi.json", "manifest.json", "planning-job.json"):
                with self.subTest(name=name):
                    (path / name).write_bytes(b"{}\n")
                    with self.assertRaisesRegex(ValueError, "unapproved SHA-256"):
                        contract.verify(path, approved)
                    (path / name).write_bytes(files[name])

    def test_approved_contract_matches_manifest(self):
        path = SCRIPTS.parent / "contracts" / "1.0.0"
        files = contract.verify(path)
        fixture = contract.strict_json(files["auth-providers.json"])
        self.assertIsNone(fixture["providers"][1]["unavailableReason"])
        self.assertEqual(contract.strict_json(files["planning-job.json"])["revision"], 42)

    def test_zip_content_policy(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "transfer.zip"
            with zipfile.ZipFile(path, "w") as archive:
                for name in contract.APPROVED:
                    archive.writestr(name if name != "README.md" else "../README.md", b"sample")
            with self.assertRaisesRegex(ValueError, "archive SHA-256"):
                contract.verify_archive(path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            with patch.object(contract, "ARCHIVE_SHA256", digest):
                with self.assertRaisesRegex(ValueError, "five approved top-level names"):
                    contract.verify_archive(path)

    def test_manifest_map_must_match_independent_pin(self):
        path = SCRIPTS.parent / "contracts" / "1.0.0"
        contents = contract.verify(path)
        altered = contract.strict_json(contents["manifest.json"])
        altered["files"]["openapi.json"] = "0" * 64
        contents["manifest.json"] = json.dumps(altered).encode()
        digest = hashlib.sha256(contents["manifest.json"]).hexdigest()
        approved = dict(contract.APPROVED, **{"manifest.json": digest})
        with self.assertRaisesRegex(ValueError, "manifest metadata"):
            contract.verify_files(contents, approved)

    def test_public_scanner(self):
        self.assertIsNotNone(public.inspect("apps/telegram/.env", b"sample"))
        self.assertIsNotNone(public.inspect("docs/sample.txt", b"-----BEGIN " +
                                            b"OPENSSH PRIVATE KEY-----"))
        self.assertIsNotNone(public.inspect("apps/telegram/build.gradle.kts", b"org." +
                                            b"postgresql"))
        self.assertIsNone(public.inspect("docs/sample.md", b"public synthetic documentation"))


class SigningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key_temp = tempfile.TemporaryDirectory()
        path = Path(cls.key_temp.name) / "key"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "synthetic-only",
                        "-f", str(path)], check=True)
        cls.pub = path.with_suffix(".pub").read_text().strip()
        cls.fp = subprocess.check_output(
            ["ssh-keygen", "-E", "sha256", "-lf", str(path.with_suffix(".pub"))],
            text=True,
        ).split()[1]
        cls.bundle = ".".join(base64.b64encode(value).decode()
                              for value in (path.read_bytes(), b"synthetic-only"))
        path.unlink()

    @classmethod
    def tearDownClass(cls):
        cls.key_temp.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.addCleanup(self.clean_directory)
        self.remote = self.directory / "remote.git"
        self.repo = self.directory / "repo"
        self.work = self.directory / "work"
        self.work.mkdir(mode=0o700)
        for args in (("init", "--bare", str(self.remote)), ("init", "-b", "work", str(self.repo))):
            subprocess.run(["git", "init", "-q", *args[1:]], check=True)
        original = Path.cwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, original)
        self.trust = signing.Trust(str(self.remote), "Synthetic <test@example.test>", self.fp)
        signing.git("remote", "add", "origin", str(self.remote))
        self.env = {
            "EATLAND_SIGNING_MODE": "cloud-personal",
            "EATLAND_SIGNING_FINGERPRINT": self.fp,
            "EATLAND_SIGNING_PUBKEY": self.pub,
        }
        patcher = patch.dict(os.environ, self.env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.execute("init")

    def clean_directory(self):
        self.temp.cleanup()
        self.assertFalse(self.directory.exists())

    def execute(self, action, **kwargs):
        from argparse import Namespace

        agents = []
        popen = subprocess.Popen

        def track_agent(command, *args, **options):
            process = popen(command, *args, **options)
            if command[0] == "ssh-agent":
                agents.append(process)
            return process

        try:
            with patch.object(subprocess, "Popen", side_effect=track_agent):
                signing.execute(Namespace(action=action, **kwargs), self.trust, self.work, self.bundle)
        finally:
            self.assertTrue(all(process.poll() is not None for process in agents))
            self.assertFalse((self.work / "agent").exists())

    def tree(self, content="one"):
        Path("test.txt").write_text(content)
        signing.git("add", "test.txt")
        return signing.index_tree()

    def test_signed_root_and_successor(self):
        tree = self.tree()
        with patch("builtins.print"):
            self.execute("check")
            self.execute("commit", base="ROOT", tree=tree, title="Synthetic root")
            tip = signing.local_head()
            self.execute("push", base="ROOT", tree=tree, tip=tip, title="Synthetic root")
            new_tree = self.tree("two")
            self.execute("commit", base=tip, tree=new_tree, title="Synthetic successor")
            self.execute("push", base=tip, tree=new_tree, tip=signing.local_head(),
                         title="Synthetic successor")
        self.assertFalse((self.work / "agent").exists())

    def test_bundle_format(self):
        for value in (None, "", ".", "YQ==.Yg==.Yw==", "###.Yg==", "YQ==.Yg=="):
            with self.subTest(value=value), self.assertRaises(signing.Rejected):
                signing.decode_bundle(value)

    def test_mode_fingerprint_key_and_identity(self):
        for name, value in (("EATLAND_SIGNING_MODE", ""), ("EATLAND_SIGNING_MODE", "local"),
                            ("EATLAND_SIGNING_FINGERPRINT", self.fp.lower()),
                            ("EATLAND_SIGNING_PUBKEY", "not a key"),
                            ("GIT_AUTHOR_EMAIL", "other@example.test")):
            with self.subTest(name=name), patch.dict(os.environ, {name: value}):
                with self.assertRaises(signing.Rejected):
                    self.execute("check")

    def test_changed_tree_base_tip_and_remote(self):
        tree = self.tree()
        self.tree("changed")
        for kwargs in (dict(base="ROOT", tree=tree), dict(base="1" * 40, tree=tree)):
            with self.assertRaises(signing.Rejected):
                self.execute("commit", title="Synthetic stale", **kwargs)
        with self.assertRaisesRegex(signing.Rejected, "approved TIP"):
            self.execute("push", base="ROOT", tree=tree, title="Synthetic stale", tip="2" * 40)
        signing.git("remote", "set-url", "origin", str(self.directory / "wrong"))
        with self.assertRaisesRegex(signing.Rejected, "origin URL"):
            self.execute("base")

    def test_wrong_bundle_key_and_cleanup(self):
        path = self.directory / "different"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "synthetic-only",
                        "-f", str(path)], check=True)
        self.bundle = ".".join(base64.b64encode(value).decode() for value in
                               (path.read_bytes(), b"synthetic-only"))
        path.unlink()
        with self.assertRaisesRegex(signing.Rejected, "bundle key differs"):
            self.execute("check")
        self.assertFalse((self.work / "agent").exists())

    def test_signed_data_tampering(self):
        tree = self.tree()
        with patch("builtins.print"):
            self.execute("commit", base="ROOT", tree=tree, title="Synthetic root")
        original = signing.git("cat-file", "commit", signing.local_head()).stdout
        tampered = original.replace(b"Synthetic root\n", b"Synthetic edit\n")
        tip = signing.output(signing.git("hash-object", "-t", "commit", "-w", "--stdin",
                                         data=tampered))
        with self.assertRaisesRegex(signing.Rejected, "verify-commit"):
            signing.verify(self.trust, self.work / "allowed_signers", "ROOT", tree, tip,
                           "Synthetic edit")

    def test_unsigned_and_root_over_history(self):
        tree = self.tree()
        unsigned = signing.output(signing.git("commit-tree", tree, "-m", "Synthetic unsigned"))
        signing.git("update-ref", "refs/heads/work", unsigned)
        signing.git("push", "origin", f"{unsigned}:refs/heads/main")
        with self.assertRaisesRegex(signing.Rejected, "BASE changed"):
            self.execute("commit", base="ROOT", tree=tree, title="Synthetic root")
        with self.assertRaisesRegex(signing.Rejected, "verify-commit"):
            self.execute("push", base="ROOT", tree=tree, title="Synthetic unsigned", tip=unsigned)


if __name__ == "__main__":
    unittest.main()
