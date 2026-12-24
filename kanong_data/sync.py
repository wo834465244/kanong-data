# -*- coding: utf-8 -*-
"""同步逻辑：列表页 → 入库 → 新帖拉详情。"""
import json
import time

from . import http, parse
from .db import DB


def load_config(path=None):
    import os
    default = {
        "db": "data/kanong.db",
        "fid": 282,
        "pages": 5,
        "orderby": None,
        "interval": 60,
        "sleep": 0.4,
        "max_detail_per_sync": 40,
        "detail_pages": 1,
        "full_sweep_every": 10,
        "push_on_new": True,
    }
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            default.update(json.load(f))
    # 多版块: fids=[282,169,...]；没配就退回单个 fid
    f = default.get("fids")
    if not f:
        f = [default.get("fid", 282)]
    if isinstance(f, (int, str)):
        f = [f]
    default["fids"] = [int(x) for x in f]
    default["fid"] = default["fids"][0]
    # 相对路径一律相对项目根目录，避免 cwd 不同导致 db 跑偏
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.path.isabs(default["db"]):
        default["db"] = os.path.join(root, default["db"])
    return default


def fids_of(cfg):
    f = cfg.get("fids")
    if not f:
        f = [cfg.get("fid", 282)]
    if isinstance(f, (int, str)):
        f = [f]
    return [int(x) for x in f]


def sync_once(cfg, db=None, verbose=True):
    """抓每个 fid 的 pages 页列表 + 缺详情的帖子。返回统计 dict。"""
    own = db is None
    db = db or DB(cfg["db"])
    fetcher = http.Fetcher(sleep=cfg.get("sleep", 0.4))
    fids = fids_of(cfg)
    pages = cfg["pages"]
    if isinstance(pages, int):
        pages = list(range(1, pages + 1))

    st = {"list_rows": 0, "new": 0, "updated": 0, "details": 0, "errors": []}
    budget = int(cfg.get("max_detail_per_sync", 40) or 0)
    try:
        for fid in fids:
            board = db.board_name(fid)
            for p in pages:
                url = http.list_url(fid, p, cfg.get("orderby"))
                try:
                    htmltext = fetcher.get(url, referer=http.BASE)
                except Exception as e:  # noqa: BLE001
                    st["errors"].append(f"list f{fid} p{p}: {e}")
                    continue
                if p == 1:
                    board = parse.parse_board_name(htmltext) or board
                    db.set_board(fid, board)
                rows = parse.parse_list(htmltext)
                st["list_rows"] += len(rows)
                for r in rows:
                    state = db.upsert_thread(r, fid, board)
                    if state == "new":
                        st["new"] += 1
                    elif state == "updated":
                        st["updated"] += 1
                db.conn.commit()
                if verbose:
                    print(f"  [list f{fid} p{p}] {url} -> {len(rows)} rows")

            # 详情：每个 fid 用共享预算
            if budget > 0:
                todo = db.threads_need_detail(fid, budget)
                for row in todo:
                    tid = row["tid"]
                    try:
                        thtml = fetcher.get(http.thread_url(tid, 1), referer=http.BASE)
                        d = parse.parse_thread(thtml, tid)
                        db.save_detail(d)
                        db.conn.commit()
                        st["details"] += 1
                        budget -= 1
                        if verbose:
                            print(f"  [detail] {tid} posts={d['post_count']} chars={len(d['content_text'])}")
                    except Exception as e:  # noqa: BLE001
                        st["errors"].append(f"detail {tid}: {e}")

        db.log_sync(",".join(map(str, fids)), ",".join(map(str, pages)), st["list_rows"],
                    st["new"], st["updated"], st["details"],
                    "; ".join(st["errors"])[:500])
        if verbose:
            print("  [sync]", st)
        return st
    finally:
        if own:
            db.close()


class _Tee:
    """把 stdout 同时写到控制台和日志文件。"""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            try:
                st.write(s)
            except Exception:  # noqa: BLE001
                pass
        return len(s)

    def flush(self):
        for st in self.streams:
            try:
                st.flush()
            except Exception:  # noqa: BLE001
                pass


def run_loop(cfg, interval=None, max_cycles=None, log_file=None):
    """每 interval 秒同步一次。"""
    import sys
    interval = interval or cfg.get("interval", 60)
    db = DB(cfg["db"])
    logf = open(log_file, "a", encoding="utf-8") if log_file else None
    old_stdout = sys.stdout
    if logf:
        sys.stdout = _Tee(old_stdout, logf)
    sweep_every = int(cfg.get("full_sweep_every", 10) or 10)
    base_pages = cfg["pages"]
    if isinstance(base_pages, int):
        base_pages = list(range(1, base_pages + 1))
    cycle = 0
    try:
        while True:
            cycle += 1
            t0 = time.time()
            # 每分钟只扫第 1 页（新帖都在这里）；每 sweep_every 轮做一次全量 1~N 页扫
            full = ((cycle - 1) % sweep_every == 0)
            c = dict(cfg)
            c["pages"] = base_pages if full else [1]
            print(f"\n=== sync #{cycle} @ {time.strftime('%Y-%m-%d %H:%M:%S')} "
                  f"{'[full ' + str(base_pages) + 'p]' if full else '[page 1]'} ===", flush=True)
            st = None
            try:
                st = sync_once(c, db)
            except Exception as e:  # noqa: BLE001
                print("  [FATAL]", e, flush=True)
            # 业务规则: 只要有新帖，就把最新数据库提交并推到 git
            if st and st.get("new", 0) > 0 and cfg.get("push_on_new", True):
                from .gitpush import push_db
                msg = (f"auto: 新帖 {st['new']} 条 — 数据库同步 "
                       f"@{time.strftime('%Y-%m-%d %H:%M:%S')}")
                ok, info = push_db(cfg["db"], msg)
                print(f"  [git] {'OK' if ok else 'FAIL'} {info}", flush=True)
            if max_cycles and cycle >= max_cycles:
                break
            sleep = max(1.0, interval - (time.time() - t0))
            print(f"  ... next in {sleep:.0f}s", flush=True)
            time.sleep(sleep)
    finally:
        sys.stdout = old_stdout
        if logf:
            logf.close()
        db.close()
