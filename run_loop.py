# -*- coding: utf-8 -*-
"""常驻循环入口：每分钟同步一次。写 data/.pid 与 data/_state.json 便于查看。"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from kanong_data import sync  # noqa: E402

DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)

pid = os.getpid()
with open(os.path.join(DATA, ".pid"), "w") as f:
    f.write(str(pid))
with open(os.path.join(DATA, "_state.json"), "w", encoding="utf-8") as f:
    json.dump({"pid": pid, "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
               "interval": 60, "fid": 282, "pages": 5}, f, ensure_ascii=False)

print(f"START pid={pid}", flush=True)
cfg = sync.load_config(os.path.join(ROOT, "config.json"))
sync.run_loop(cfg, log_file=os.path.join(DATA, "sync.log"))
