# -*- coding: utf-8 -*-
import sqlite3, json, glob, sys
base = sys.argv[1]
for db in glob.glob(base + r"\conversations\*\_system\commerce_tasks.sqlite"):
    c = sqlite3.connect(db); c.row_factory = sqlite3.Row
    tabs = [r[0] for r in c.execute("select name from sqlite_master where type='table'")]
    for t in tabs:
        for row in c.execute(f"select * from {t}"):
            d = dict(row)
            print("==", db.split("conversations")[-1][:45], t)
            print(json.dumps({k: (str(v)[:500] if v is not None else None) for k, v in d.items()}, ensure_ascii=False))
    c.close()
