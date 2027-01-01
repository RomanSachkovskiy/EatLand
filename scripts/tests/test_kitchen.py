"""Host SQL semantics using the actual schema. Does not verify encryption."""
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "apps/eatland/android/app/src/main/java/eatland/client/Kitchen.java"
DDL = re.findall(r'^        "(CREATE [^"]+)"', SOURCE.read_text(), re.M)


def migrate(db):
    for sql in DDL:
        db.execute(sql)
    db.execute("PRAGMA user_version=3")


def previous(db):
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("CREATE TABLE guest(id TEXT PRIMARY KEY NOT NULL,payload TEXT,revision INTEGER NOT NULL DEFAULT 0)")
    db.execute("INSERT INTO guest VALUES('g','synthetic',7)")
    db.execute("PRAGMA user_version=2")
    db.commit()


class Schema(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        previous(self.db)
        self.db.execute("BEGIN")
        migrate(self.db)
        self.db.commit()

    def test_interruption_preserves_old_profile(self):
        with sqlite3.connect(":memory:") as db:
            previous(db)
            db.execute("BEGIN")
            migrate(db)
            db.rollback()
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (2,))
            self.assertEqual(db.execute("SELECT * FROM guest").fetchall(), [('g', 'synthetic', 7)])
            migrate(db)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (3,))

    def test_v3_plan_migration(self):
        source = SOURCE.with_name("CipherStore.java").read_text()
        ddl = re.findall(r'db\.execSQL\("([^"]+)"', source.split("if (version == 3) {")[1].split("db.setVersion(4)")[0])
        self.assertEqual(len(ddl), 4)
        db = self.db
        db.execute("INSERT INTO product VALUES('p','g',1,'rice','{}')")
        db.execute("INSERT INTO lot VALUES('l','g',1,'p',10,null,'{}')")
        db.execute("INSERT INTO movement VALUES('m','g','op','l',1,10,'{}')")
        db.commit()
        for rollback in (True, False):
            db.execute("BEGIN")
            for sql in ddl:
                db.execute(sql)
            db.execute("PRAGMA user_version=4")
            if rollback:
                db.rollback()
                self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (3,))
            else:
                db.commit()
                self.assertEqual(db.execute("SELECT epoch,revision FROM guest").fetchone(), (0, 7))
            self.assertEqual(db.execute("SELECT remaining,delta FROM lot JOIN movement ON lot.id=movement.lot").fetchone(), (10, 10))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v4_intent_migration_and_interrupted_receipt(self):
        source = SOURCE.with_name("CipherStore.java").read_text()

        def statements(version):
            block = source.split(f"if (version == {version}) {{")[1].split(f"db.setVersion({version + 1})")[0]
            return re.findall(r'db\.execSQL\("([^"]+)"', block)

        db = self.db
        for sql in statements(3):
            db.execute(sql)
        db.execute("PRAGMA user_version=4")
        db.execute("INSERT INTO product VALUES('p','g',1,'rice','{}')")
        db.execute("INSERT INTO lot VALUES('l','g',1,'p',10,null,'{}')")
        db.execute("INSERT INTO movement VALUES('m','g','op','l',1,10,'{}')")
        db.execute("INSERT INTO recipe VALUES('r','g',1,'v','{}')")
        db.execute("INSERT INTO edition VALUES('v','r','old')")
        db.execute("INSERT INTO meal VALUES('a','g',1,'v','planned')")
        db.execute("INSERT INTO meal_history VALUES('a',1,'planned')")
        db.commit()
        original = list(db.iterdump())
        ddl = statements(4)
        self.assertEqual(len(ddl), 3)
        for rollback in (True, False):
            db.execute("BEGIN")
            for sql in ddl:
                db.execute(sql)
            db.execute("PRAGMA user_version=5")
            if rollback:
                db.rollback()
                self.assertEqual(list(db.iterdump()), original)
                self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (4,))
            else:
                db.commit()
        self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (5,))
        self.assertEqual(db.execute("SELECT payload,revision,epoch FROM guest").fetchone(), ("synthetic", 7, 0))
        self.assertEqual(db.execute("SELECT data FROM meal_history").fetchone(), ("planned",))
        self.assertEqual(db.execute("SELECT data FROM edition").fetchone(), ("old",))
        self.assertEqual(db.execute("SELECT remaining,delta FROM lot JOIN movement ON lot.id=movement.lot").fetchone(), (10, 10))
        insert = "INSERT INTO kitchen_intent(guest,token,kind,body,base,state) VALUES(?,?,'cook','fixture',0,'pending')"
        db.execute(insert, ("g", "one"))
        db.commit()
        with self.assertRaises(sqlite3.IntegrityError), db:
            db.execute(insert, ("g", "two"))
        with self.assertRaises(sqlite3.IntegrityError), db:
            db.execute(insert, ("foreign", "one"))
        with self.assertRaises(sqlite3.IntegrityError), db:
            db.execute("UPDATE lot SET remaining=0 WHERE id='l'")
            db.execute("UPDATE guest SET epoch=epoch+1")
            db.execute("UPDATE kitchen_intent SET state='applied' WHERE token='one'")
        self.assertEqual(db.execute("SELECT remaining FROM lot").fetchone(), (10,))
        self.assertEqual(db.execute("SELECT epoch FROM guest").fetchone(), (0,))
        self.assertEqual(db.execute("SELECT state,result FROM kitchen_intent").fetchone(), ("pending", None))
        db.execute("UPDATE kitchen_intent SET state='aborted'")
        db.commit()
        with self.assertRaises(sqlite3.IntegrityError), db:
            db.execute(insert, ("g", "one"))
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v4_file_reopen_and_v5_receipt_survive_interruption(self):
        # Synthetic SQLite only. Android package replacement is a separate check.
        source = SOURCE.with_name("CipherStore.java").read_text()

        def upgrade(db, version):
            block = source.split(f"if (version == {version}) {{")[1]
            block = block.split(f"db.setVersion({version + 1})")[0]
            for sql in re.findall(r'db\.execSQL\("([^"]+)"', block):
                db.execute(sql)
            db.execute(f"PRAGMA user_version={version + 1}")

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.db"
            db = sqlite3.connect(path)
            self.db.backup(db)
            db.execute("PRAGMA foreign_keys=ON")
            upgrade(db, 3)
            db.execute("INSERT INTO product VALUES('p','g',1,'rice','{}')")
            db.execute("INSERT INTO lot VALUES('l','g',1,'p',10,null,'{}')")
            db.execute("INSERT INTO movement VALUES('m','g','op','l',1,10,'{}')")
            db.commit()
            original = list(db.iterdump())
            db.execute("BEGIN")
            upgrade(db, 4)
            db.close()  # No commit during migration.
            db = sqlite3.connect(path)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (4,))
            self.assertEqual(list(db.iterdump()), original)
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN")
            upgrade(db, 4)
            db.execute("INSERT INTO kitchen_intent(guest,token,kind,body,base,state,result) "
                       "VALUES('g','a','buy','fixture',0,'applied','receipt')")
            db.execute("UPDATE guest SET epoch=1")
            db.commit()
            db.execute("UPDATE lot SET remaining=0")
            db.execute("UPDATE guest SET epoch=2")
            db.close()  # Interrupted next transaction.
            for _ in range(2):
                db = sqlite3.connect(path)
                try:
                    self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (5,))
                    self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
                    self.assertEqual(db.execute("SELECT * FROM guest").fetchall(),
                                     [('g', 'synthetic', 7, 1)])
                    self.assertEqual(db.execute("SELECT remaining FROM lot").fetchall(), [(10,)])
                    self.assertEqual(db.execute("SELECT delta FROM movement").fetchall(), [(10,)])
                    self.assertEqual(db.execute("SELECT token,state,result FROM kitchen_intent").fetchall(),
                                     [('a', 'applied', 'receipt')])
                finally:
                    db.close()

    def test_history_and_scope(self):
        db = self.db
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO guest VALUES('other',null,0)")
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO product VALUES('x','other',1,'grain','{}')")
        db.execute("INSERT INTO product VALUES('p','g',1,'rice','{}')")
        db.execute("INSERT INTO recipe VALUES('r','g',1,'v1','{}')")
        db.execute("INSERT INTO edition VALUES('v1','r','old')")
        db.execute("INSERT INTO ingredient VALUES('v1',0,'p','rice')")
        db.execute("INSERT INTO step VALUES('v1',0,'mix')")
        db.execute("INSERT INTO edition VALUES('v2','r','new')")
        db.execute("UPDATE recipe SET version='v2',rev=2")
        db.execute("INSERT INTO favorite VALUES('r')")
        db.commit()
        self.assertEqual(db.execute("SELECT data FROM edition WHERE id='v1'").fetchone(), ('old',))
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("DELETE FROM product")
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_duplicate_operation_rolls_back_quantity(self):
        db = self.db
        db.execute("INSERT INTO product VALUES('p','g',1,'milk','{}')")
        db.execute("INSERT INTO lot VALUES('l','g',1,'p',10,null,'{}')")
        db.execute("INSERT INTO movement VALUES('m','g','op','l',1,10,'{}')")
        db.commit()
        with self.assertRaises(sqlite3.IntegrityError), db:
            db.execute("UPDATE lot SET remaining=0,rev=2")
            db.execute("INSERT INTO movement VALUES('n','g','op','l',2,-10,'{}')")
        self.assertEqual(db.execute("SELECT rev,remaining FROM lot").fetchone(), (1, 10))
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("UPDATE lot SET remaining=-1")

    def test_serial_writers_reject_stale_snapshot(self):
        import tempfile
        with tempfile.TemporaryDirectory() as work:
            file = Path(work) / "synthetic.db"
            first = sqlite3.connect(file, timeout=0)
            second = sqlite3.connect(file, timeout=0)
            try:
                self.db.backup(first)
                first.execute("INSERT INTO product VALUES('p','g',1,'milk','{}')")
                first.execute("INSERT INTO lot VALUES('l','g',1,'p',10,null,'{}')")
                first.commit()
                revision, = second.execute("SELECT rev FROM lot WHERE id='l'").fetchone()
                first.execute("BEGIN IMMEDIATE")
                with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                    second.execute("BEGIN IMMEDIATE")
                first.execute("UPDATE lot SET remaining=7,rev=2 WHERE id='l'")
                first.commit()
                second.execute("BEGIN IMMEDIATE")
                current, = second.execute("SELECT rev FROM lot WHERE id='l'").fetchone()
                self.assertNotEqual(current, revision)
                second.rollback()
                self.assertEqual(second.execute("SELECT remaining FROM lot").fetchone(), (7,))
            finally:
                first.close()
                second.close()
