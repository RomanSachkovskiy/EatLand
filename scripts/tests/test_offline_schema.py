"""Host-side SQL semantics and source manifest checks only. No cipher claims."""
from pathlib import Path
import re
import sqlite3
import unittest
from xml.etree import ElementTree


SRC = Path(__file__).resolve().parents[2] / "apps/eatland/android/app/src"
ANDROID = "{http://schemas.android.com/apk/res/android}"


class OfflineSchemaTests(unittest.TestCase):
    def setUp(self):
        source = (SRC / "main/java/eatland/client/CipherStore.java").read_text()
        self.sql = re.findall(r'db\.execSQL\("([^"]+)"', source)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.execute("CREATE TABLE guest")
        self.execute("INSERT INTO", ("guest-a",))
        self.db.commit()

    def execute(self, prefix, params=()):
        query, = [query for query in self.sql if query.startswith(prefix)]
        return self.db.execute(query, params)

    def test_interrupted_migration_and_compare_and_swap(self):
        self.db.execute("BEGIN")
        self.execute("ALTER TABLE guest ADD COLUMN revision")
        self.execute("ALTER TABLE guest ADD COLUMN epoch")
        self.execute("UPDATE", ("discard", "guest-a", 0))
        self.db.rollback()
        self.assertEqual(self.db.execute("SELECT * FROM guest").fetchall(), [("guest-a", None)])
        self.execute("ALTER TABLE guest ADD COLUMN revision")
        self.execute("ALTER TABLE guest ADD COLUMN epoch")
        self.assertEqual(self.execute("UPDATE", ("first", "guest-a", 0)).rowcount, 1)
        self.assertEqual(self.execute("UPDATE", ("stale", "guest-a", 0)).rowcount, 0)
        self.assertEqual(self.execute("UPDATE", ("other", "guest-b", 1)).rowcount, 0)
        self.db.commit()
        self.execute("UPDATE", ("discard", "guest-a", 1))
        self.db.rollback()
        self.assertEqual(self.db.execute("SELECT * FROM guest").fetchall(), [("guest-a", "first", 1, 1)])

    def test_backup_exclusions(self):
        app = ElementTree.parse(SRC / "main/AndroidManifest.xml").find("application")
        self.assertEqual(app.get(ANDROID + "allowBackup"), "false")
        self.assertEqual(app.get(ANDROID + "fullBackupContent"), "false")
        self.assertEqual(app.get(ANDROID + "dataExtractionRules"), "@xml/data_extraction_rules")
        rules = ElementTree.parse(SRC / "main/res/xml/data_extraction_rules.xml")
        for mode in ("cloud-backup", "device-transfer"):
            excluded = {e.get("domain") for e in rules.findall(mode + "/exclude") if e.get("path") == "."}
            self.assertTrue({"root", "file", "database", "sharedpref", "external"} <= excluded)
