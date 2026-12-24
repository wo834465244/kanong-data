# -*- coding: utf-8 -*-
"""验证“新数据会自动入库”：拷一份 db 当试验库，删掉最新帖子，再跑一次 sync 看它是否被补回。"""
import os, shutil, sqlite3, subprocess, sys, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = os.path.join(ROOT, "data", "kanong.db")
test_db = os.path.join(ROOT, "data", "_test_restore.db")
tmp_cfg = os.path.join(ROOT, "data", "_test_cfg.json")
sys.stdout.reconfigure(encoding="utf-8")

shutil.copyfile(src, test_db)
c = sqlite3.connect(test_db)
tid = c.execute("select max(tid) from threads").fetchone()[0]
title = c.execute("select title from threads where tid=?", (tid,)).fetchone()[0]
c.execute("delete from posts where tid=?", (tid,))
c.execute("delete from threads where tid=?", (tid,))
c.commit()
print("试验库已删:", tid, title[:30])
print("删后 count:", c.execute("select count(*) from threads").fetchone()[0])
c.close()

json.dump({"db": test_db, "fid": 282, "pages": 1, "sleep": 0.5, "max_detail_per_sync": 5},
          open(tmp_cfg, "w", encoding="utf-8"))
r = subprocess.run([sys.executable, "-m", "kanong_data", "--config", tmp_cfg, "sync"],
                   cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
print("--- sync 输出 ---")
print(r.stdout.strip()[-600:])
c = sqlite3.connect(test_db)
back = c.execute("select tid,title,content_text is not null,post_count from threads where tid=?", (tid,)).fetchone()
print("补回结果:", back)
print("试验库 count:", c.execute("select count(*) from threads").fetchone()[0])
c.close()
for f in (test_db, tmp_cfg):
    try: os.remove(f)
    except Exception: pass
