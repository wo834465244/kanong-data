# -*- coding: utf-8 -*-
"""命令行入口: python -m kanong_data <cmd>"""
import argparse
import json
import os
import sys

from . import sync, parse, http
from .db import DB


def _apply_fids(cfg, a):
    """--fids 169,282 或 --fid 169 覆盖配置里的版块列表。"""
    if getattr(a, "fids", None):
        cfg["fids"] = parse_pages(a.fids)
    if getattr(a, "fid", None):
        cfg["fids"] = [a.fid]
    cfg["fid"] = cfg["fids"][0]
    return cfg


def cmd_sync(a):
    cfg = sync.load_config(a.config)
    _apply_fids(cfg, a)
    if a.pages:
        cfg["pages"] = parse_pages(a.pages)
    if a.orderby:
        cfg["orderby"] = a.orderby
    if a.sleep is not None:
        cfg["sleep"] = a.sleep
    if a.max_detail is not None:
        cfg["max_detail_per_sync"] = a.max_detail
    print(f"[sync] fids={cfg['fids']} pages={cfg['pages']} db={cfg['db']}")
    st = sync.sync_once(cfg)
    print(json.dumps(st, ensure_ascii=False, indent=1))


def parse_pages(s):
    out = []
    for part in str(s).split(","):
        part = part.strip()
        if "-" in part:
            x, y = part.split("-")
            out += list(range(int(x), int(y) + 1))
        elif part:
            out.append(int(part))
    return out


def cmd_loop(a):
    cfg = sync.load_config(a.config)
    _apply_fids(cfg, a)
    if a.pages:
        cfg["pages"] = parse_pages(a.pages)
    if a.sleep is not None:
        cfg["sleep"] = a.sleep
    print(f"[loop] fids={cfg['fids']} pages={cfg['pages']} interval={a.interval or cfg['interval']}s")
    logf = a.log
    if logf and not os.path.isabs(logf):
        logf = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), logf)
    sync.run_loop(cfg, interval=a.interval, max_cycles=a.max_cycles, log_file=logf)


def _rowview(r):
    keys = ["tid", "title", "author", "post_time", "replies", "views",
            "last_reply_time", "last_reply_user", "url"]
    return {k: r[k] for k in keys if k in r.keys()}


def cmd_list(a):
    cfg = sync.load_config(a.config)
    db = DB(cfg["db"])
    if a.fid:
        rows = db.conn.execute(
            "SELECT * FROM threads WHERE fid=? ORDER BY tid DESC LIMIT ?", (a.fid, a.limit)).fetchall()
    else:
        rows = db.conn.execute(
            "SELECT * FROM threads ORDER BY tid DESC LIMIT ?", (a.limit,)).fetchall()
    for r in rows:
        print(f"f{r['fid']} {r['tid']} | {r['post_time']} | 回{r['replies']} 看{r['views']} | "
              f"{r['author']} | {r['title'][:50]}")
    print(f"-- {len(rows)} rows (fid={a.fid or 'all'})")
    db.close()


def cmd_show(a):
    cfg = sync.load_config(a.config)
    db = DB(cfg["db"])
    r = db.get_thread(a.tid)
    if not r:
        print("not found"); return
    print(json.dumps(_rowview(r), ensure_ascii=False, indent=1))
    print("--- content ---")
    print((r["content_text"] or "(no detail)")[:3000])
    posts = db.conn.execute(
        "SELECT pid, author, posted_at, content_text FROM posts WHERE tid=? ORDER BY pid",
        (a.tid,)).fetchall()
    if posts:
        print(f"--- posts: {len(posts)} ---")
        for p in posts:
            print(f"[{p['pid']}] {p['author']} @ {p['posted_at']}: {p['content_text'][:120]}")
    db.close()


def cmd_stats(a):
    cfg = sync.load_config(a.config)
    db = DB(cfg["db"])
    print(json.dumps(db.stat(a.fid), ensure_ascii=False, indent=1))
    for b in db.boards():
        n = db.conn.execute("SELECT COUNT(*) FROM threads WHERE fid=?", (b["fid"],)).fetchone()[0]
        print(f"  board fid={b['fid']} {b['name']}  threads={n}")
    rows = db.conn.execute(
        "SELECT ts, list_rows, new_threads, updated_threads, details_fetched, error "
        "FROM sync_log ORDER BY id DESC LIMIT 10").fetchall()
    for r in rows:
        print(dict(r))
    db.close()


def cmd_serve(a):
    from . import api
    cfg = sync.load_config(a.config)
    api.serve(cfg, host=a.host, port=a.port)


def _resolve_log(p):
    if not p:
        return None
    return p if os.path.isabs(p) else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)


def cmd_run(a):
    """单进程：API + 同步循环。"""
    from . import runner
    cfg = sync.load_config(a.config)
    _apply_fids(cfg, a)
    if a.pages:
        cfg["pages"] = parse_pages(a.pages)
    if a.sleep is not None:
        cfg["sleep"] = a.sleep
    runner.run_all(cfg, host=a.host, port=a.port, log_file=_resolve_log(a.log),
                   interval=a.interval)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kanong_data")
    ap.add_argument("--config", default=None, help="config.json 路径")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sync", help="同步一次")
    s.add_argument("--fid", type=int); s.add_argument("--fids", help="多个版块, 如 282,169")
    s.add_argument("--pages"); s.add_argument("--orderby")
    s.add_argument("--sleep", type=float); s.add_argument("--max-detail", type=int)
    s.set_defaults(fn=cmd_sync)

    lp = sub.add_parser("loop", help="循环同步")
    lp.add_argument("--fid", type=int); lp.add_argument("--fids", help="多个版块, 如 282,169")
    lp.add_argument("--pages")
    lp.add_argument("--interval", type=int); lp.add_argument("--sleep", type=float)
    lp.add_argument("--max-cycles", type=int)
    lp.add_argument("--log", default=None, help="日志文件(相对项目根)")
    lp.set_defaults(fn=cmd_loop)

    ls = sub.add_parser("list", help="看本地已抓的帖子列表")
    ls.add_argument("--fid", type=int); ls.add_argument("--limit", type=int, default=20)
    ls.set_defaults(fn=cmd_list)

    sh = sub.add_parser("show", help="看某帖详情")
    sh.add_argument("tid", type=int)
    sh.set_defaults(fn=cmd_show)

    st = sub.add_parser("stats", help="统计")
    st.add_argument("--fid", type=int)
    st.set_defaults(fn=cmd_stats)

    sv = sub.add_parser("serve", help="启动本地只读 JSON 接口")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    sv.set_defaults(fn=cmd_serve)

    ra = sub.add_parser("run", help="单进程跑：API + 同步循环（推荐）")
    ra.add_argument("--host", default="127.0.0.1")
    ra.add_argument("--port", type=int, default=8000)
    ra.add_argument("--fid", type=int); ra.add_argument("--fids", help="多个版块, 如 282,169")
    ra.add_argument("--pages")
    ra.add_argument("--interval", type=int); ra.add_argument("--sleep", type=float)
    ra.add_argument("--log", default=None)
    ra.set_defaults(fn=cmd_run)

    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
