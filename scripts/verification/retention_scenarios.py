"""Synthetic reference for the release-retention specification. In-memory fixtures only."""

from dataclasses import dataclass, replace
import re
import unittest

COMPONENTS = ("Android", "Web", "Telegram")
DIGEST = "a" * 64


@dataclass(frozen=True)
class Build:
    component: str
    stable_id: str
    completed: int
    artifact: str
    digest: str = DIGEST
    provenance: bool = True
    successful: bool = True
    protected: frozenset[str] = frozenset()

    def verified(self):
        return self.successful and self.provenance and re.fullmatch(r"[a-f0-9]{64}", self.digest)


class Rejected(Exception):
    pass


class ReferenceRegistry:
    def __init__(self):
        self.accepted = {component: {} for component in COMPONENTS}
        self.artifacts = {}
        self.requests = {}
        self.pending = {}
        self.deleted = []
        self.revision = 0

    def stage(self, build, actual_digest=DIGEST):
        self.artifacts[build.artifact] = actual_digest

    def verified(self, build):
        return build.verified() and self.artifacts.get(build.artifact) == build.digest

    def plan(self, request, build):
        if request in self.requests:
            if self.requests[request] != build:
                raise Rejected("changed request")
            return None
        if not self.verified(build) or build.component not in self.accepted:
            raise Rejected("unverified input")
        if any(item.component == build.component for item in self.pending.values()):
            raise Rejected("pending recovery")
        group = self.accepted[build.component]
        if build.stable_id in group:
            raise Rejected("duplicate build ID")
        removed = None
        if len(group) == 5:
            safe = [item for item in group.values() if not item.protected and self.verified(item)]
            if not safe:
                raise Rejected("no safe candidate")
            removed = min(safe, key=lambda item: (item.completed, item.stable_id))
        return self.revision, request, build, removed

    def commit(self, plan):
        if plan is None:
            return
        revision, request, build, removed = plan
        if revision != self.revision:
            raise Rejected("stale plan")
        group = self.accepted[build.component]
        if removed:
            del group[removed.stable_id]
            self.pending[request] = removed
        group[build.stable_id] = build
        self.requests[request] = build
        self.revision += 1

    def protect(self, build, reason):
        self.accepted[build.component][build.stable_id] = replace(build, protected=frozenset({reason}))
        self.revision += 1

    def recover(self, request):
        retired = self.pending.get(request)
        if retired is None:
            return False
        reference = any(item.artifact == retired.artifact
                        for group in self.accepted.values() for item in group.values())
        if reference or retired.protected or not self.verified(retired):
            return False
        del self.artifacts[retired.artifact]
        del self.pending[request]
        self.deleted.append(retired.artifact)
        return True

    def accept(self, build, request=None):
        self.commit(self.plan(request or f"{build.component}/{build.stable_id}", build))


class RetentionScenarios(unittest.TestCase):
    def setUp(self):
        self.registry = ReferenceRegistry()

    def fixture(self, index, component="Android", **changes):
        build = replace(Build(component, str(index), index, f"{component}-{index}"), **changes)
        self.registry.stage(build)
        return build

    def fill(self, count=5, component="Android"):
        builds = [self.fixture(index, component) for index in range(1, count + 1)]
        for build in builds:
            self.registry.accept(build)
        return builds

    def test_R01_first_build(self):
        self.fill(1)
        self.assertEqual(list(self.registry.accepted["Android"]), ["1"])

    def test_R02_five_builds(self):
        self.fill()
        self.assertEqual(len(self.registry.accepted["Android"]), 5)
        self.assertFalse(self.registry.pending)

    def test_R03_sixth_selects_oldest(self):
        first, *_ = self.fill()
        self.registry.accept(self.fixture(6))
        self.assertEqual(len(self.registry.accepted["Android"]), 5)
        self.assertEqual(self.registry.pending["Android/6"], first)
        self.assertTrue(self.registry.recover("Android/6"))

    def assert_protected(self, reason):
        first, second, *_ = self.fill()
        self.registry.protect(first, reason)
        self.registry.accept(self.fixture(6))
        self.assertIn(first.stable_id, self.registry.accepted["Android"])
        self.assertEqual(self.registry.pending["Android/6"], second)

    def test_R04_active(self):
        self.assert_protected("active")

    def test_R05_pinned(self):
        self.assert_protected("pinned")

    def test_R06_rollback(self):
        self.assert_protected("rollback")

    def test_R07_all_protected(self):
        for build in self.fill():
            self.registry.protect(build, "pinned")
        with self.assertRaisesRegex(Rejected, "no safe candidate"):
            self.registry.accept(self.fixture(6))
        self.assertEqual(len(self.registry.accepted["Android"]), 5)
        self.assertFalse(self.registry.pending)

    def test_R08_components_independent(self):
        for component in COMPONENTS:
            self.fill(component=component)
        self.registry.accept(self.fixture(6))
        self.assertEqual(self.registry.pending["Android/6"].component, "Android")
        for component in ("Web", "Telegram"):
            self.assertIn("1", self.registry.accepted[component])
            self.assertEqual(len(self.registry.accepted[component]), 5)

    def test_R09_stable_tie_break(self):
        for index in (2, 1, 3, 4, 5):
            self.registry.accept(self.fixture(index, completed=1))
        self.registry.accept(self.fixture(6))
        self.assertEqual(self.registry.pending["Android/6"].stable_id, "1")

    def test_R10_replay(self):
        build = self.fixture(1)
        self.registry.accept(build, "stable")
        self.registry.accept(build, "stable")
        self.assertEqual(self.registry.revision, 1)
        with self.assertRaisesRegex(Rejected, "changed request"):
            self.registry.accept(self.fixture(2), "stable")

    def test_R11_failed_build(self):
        with self.assertRaisesRegex(Rejected, "unverified input"):
            self.registry.accept(self.fixture(1, successful=False))
        self.assertFalse(self.registry.accepted["Android"])

    def test_R12_digest_mismatch(self):
        build = self.fixture(1)
        self.registry.stage(build, actual_digest="b" * 64)
        with self.assertRaisesRegex(Rejected, "unverified input"):
            self.registry.accept(build)
        first, *_ = self.fill()
        self.registry.accept(self.fixture(6))
        self.registry.stage(first, actual_digest="b" * 64)
        self.assertFalse(self.registry.recover("Android/6"))
        self.assertIn(first.artifact, self.registry.artifacts)

    def test_R13_unknown_provenance(self):
        with self.assertRaisesRegex(Rejected, "unverified input"):
            self.registry.accept(self.fixture(1, provenance=False))
        first, second, *_ = self.fill()
        self.registry.accepted["Android"][first.stable_id] = replace(first, provenance=False)
        self.registry.accept(self.fixture(6))
        self.assertEqual(self.registry.pending["Android/6"], second)

    def test_R14_concurrent_protection_change(self):
        first, second, *_ = self.fill()
        build = self.fixture(6)
        plan = self.registry.plan("race", build)
        self.registry.protect(first, "rollback")
        with self.assertRaisesRegex(Rejected, "stale plan"):
            self.registry.commit(plan)
        self.registry.accept(build, "race")
        self.assertEqual(self.registry.pending["race"], second)

    def test_R15_interruption_before_commit(self):
        self.fill()
        build = self.fixture(6)
        self.registry.plan("interrupted", build)
        self.assertNotIn("6", self.registry.accepted["Android"])
        self.assertFalse(self.registry.recover("interrupted"))
        self.registry.accept(build, "interrupted")
        self.assertIn("6", self.registry.accepted["Android"])

    def test_R16_interruption_after_commit(self):
        first, *_ = self.fill()
        self.registry.accept(self.fixture(6))
        self.assertNotIn("1", self.registry.accepted["Android"])
        self.assertIn(first.artifact, self.registry.artifacts)
        with self.assertRaisesRegex(Rejected, "pending recovery"):
            self.registry.accept(self.fixture(7))
        self.assertTrue(self.registry.recover("Android/6"))
        self.assertNotIn(first.artifact, self.registry.artifacts)

    def test_R17_recovery_replay(self):
        first, *_ = self.fill()
        self.registry.accept(self.fixture(6))
        self.assertTrue(self.registry.recover("Android/6"))
        self.assertFalse(self.registry.recover("Android/6"))
        self.assertEqual(self.registry.deleted, [first.artifact])

    def test_R18_shared_artifacts(self):
        first, *_ = self.fill()
        self.registry.accept(self.fixture(1, "Web", artifact=first.artifact))
        self.registry.accept(self.fixture(6))
        self.assertFalse(self.registry.recover("Android/6"))
        self.assertIn(first.artifact, self.registry.artifacts)
        self.assertIn("Android/6", self.registry.pending)


if __name__ == "__main__":
    unittest.main(verbosity=2)
