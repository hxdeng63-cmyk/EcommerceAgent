# -*- coding: utf-8 -*-
import glob
import sqlite3

for db in glob.glob("docs/implementation/U1-05/probes/evidence/debug4/conversations/*/_system/*.sqlite"):
    conn = sqlite3.connect(db)
    try:
        tables = [r[0] for r in
                   conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        n = None
        if "commerce_tasks" in tables:
            n = conn.execute("SELECT COUNT(*), MAX(state) FROM commerce_tasks").fetchone()
        print(db)
        print("  tables=", tables)
        print("  tasks=", n)
    finally:
        conn.close()
