"""Disposable host SQLite baseline. One positive position and N independent journal events."""
import json
from pathlib import Path
import resource
import runpy
import sqlite3
import tempfile
import time

schema = runpy.run_path("scripts/tests/test_kitchen.py")


def run(n, path):
    clock = time.perf_counter
    metrics = {"rows": n}

    def measure(name, fn):
        start = clock()
        value = fn()
        metrics[name] = round((clock() - start) * 1000, 3)
        return value

    db = measure("open", lambda: sqlite3.connect(path))
    schema["previous"](db)
    schema["migrate"](db)

    def seed():
        with db:
            db.executemany("INSERT INTO product VALUES(?,'g',1,?,?)",
                           ((i, f'продукт {i}', json.dumps(dict(name=f'Продукт {i}', basis=100000000))) for i in range(n)))
            db.execute("INSERT INTO lot VALUES('l','g',?,'0',?,null,'{}')", (n, n))
            db.executemany("INSERT INTO movement VALUES(?,'g',?,'l',?,1,'{}')", ((i, i, i+1) for i in range(n)))
            db.executemany("INSERT INTO recipe VALUES(?,'g',1,?,'{}')", ((i, i) for i in range(n)))
            db.executemany("INSERT INTO edition VALUES(?,?,'{}')", ((i, i) for i in range(n)))
            db.executemany("INSERT INTO ingredient VALUES(?,0,'0','{}')", ((i,) for i in range(n)))
            db.executemany("INSERT INTO step VALUES(?,0,'mix')", ((i,) for i in range(n)))
    measure("seed", seed)
    measure("search", lambda: db.execute("SELECT id FROM product WHERE guest='g' AND name LIKE '%99%' LIMIT 64").fetchall())
    measure("list", lambda: db.execute("SELECT data FROM recipe WHERE guest='g' ORDER BY id LIMIT 64").fetchall())
    measure("filter", lambda: db.execute("SELECT data FROM movement WHERE lot='l' ORDER BY rev DESC LIMIT 64").fetchall())

    def spend():
        with db:
            db.execute("UPDATE lot SET remaining=remaining-1,rev=rev+1 WHERE id='l' AND rev=?", (n,))
            db.execute("INSERT INTO movement VALUES('last','g','new','l',?,-1,'{}')", (n+1,))
    measure("spend", spend)
    db.close()
    metrics["bytes"] = path.stat().st_size
    metrics["peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    def reopen():
        connection = sqlite3.connect(path)
        assert connection.execute("SELECT remaining FROM lot").fetchone()[0] == n-1
        connection.close()
    measure("reopen", reopen)
    print(json.dumps(metrics))


with tempfile.TemporaryDirectory() as work:
    for size in (100, 1000, 5000, 10000, 50000):
        run(size, Path(work) / str(size))
