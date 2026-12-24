# -*- coding: utf-8 -*-
"""单进程常驻入口：API 服务(8000) + 每分钟抓取循环 + 新帖自动推 git。
写 data/.pid 与 data/_state.json 便于查看。
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from kanong_data import sync, runner  # noqa: E402

DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)

pid = os.getpid()
with open(os.path.join(DATA, ".pid"), "w") as f:
    f.write(str(pid))
with open(os.path.join(DATA, "_state.json"), "w", encoding="utf-8") as f:
    json.dump({"pid": pid, "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
               "interval": 60, "fid": 282, "pages": 5,
               "api": "http://127.0.0.1:8000/", "mode": "all-in-one"},
              f, ensure_ascii=False)

print(f"START pid={pid}  (api 8000 + sync loop, 单进程)", flush=True)
cfg = sync.load_config(os.path.join(ROOT, "config.json"))
runner.run_all(cfg, host="127.0.0.1", port=8000,
               log_file=os.path.join(DATA, "sync.log"))
