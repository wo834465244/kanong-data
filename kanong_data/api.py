# -*- coding: utf-8 -*-
"""本地只读 HTTP JSON 接口（stdlib http.server）。

启动:  python -m kanong_data serve --port 8000
接口:
  GET /health
  GET /stats?fid=282
  GET /threads?fid=282&limit=20&offset=0&q=关键词&since=2026-12-24&min_replies=5&order=tid_desc&with_detail=1
  GET /threads/<tid>                 帖子详情（含正文、图片）
  GET /threads/<tid>/posts           楼层列表
  GET /latest?fid=282&limit=20       最新帖
  GET /search?q=关键词&limit=20       标题+正文搜索
"""
import json
import os
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

DB_PATH = None
CFG = None

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def _load_index():
    try:
        with open(os.path.join(WEB_DIR, "index.html"), encoding="utf-8") as f:
            return f.read()
    except Exception:  # noqa: BLE001
        return "<!doctype html><meta charset='utf-8'><h1>kanong-data</h1><p>web/index.html 缺失</p>"


_INDEX_HTML = _load_index()

LIST_FIELDS = ("tid", "fid", "board", "title", "url", "author", "author_uid", "post_time",
               "last_reply_user", "last_reply_time", "replies", "views", "is_new",
               "first_seen_at", "last_seen_at", "post_count")
DETAIL_FIELDS = LIST_FIELDS + ("content_text", "images", "content_html", "detail_fetched_at")
ORDERS = {
    "tid_desc": "tid DESC",
    "tid_asc": "tid ASC",
    "replies_desc": "replies DESC, tid DESC",
    "views_desc": "views DESC, tid DESC",
    "last_reply_desc": "last_reply_time DESC, tid DESC",
    "new_desc": "post_time DESC, tid DESC",
}


def _conn():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def _int(q, key, default, lo=0, hi=None):
    try:
        v = int(q.get(key, [default])[0])
    except Exception:  # noqa: BLE001
        v = default
    if v < lo:
        v = lo
    if hi is not None and v > hi:
        v = hi
    return v


def _s(q, key, default=""):
    return (q.get(key, [default])[0] or default).strip()


def _row(r, fields):
    d = {k: r[k] for k in fields if k in r.keys()}
    if "images" in d and isinstance(d["images"], str):
        try:
            d["images"] = json.loads(d["images"] or "[]")
        except Exception:  # noqa: BLE001
            d["images"] = []
    if "has_detail" not in d and "content_text" in r.keys():
        d["has_detail"] = bool(r["content_text"] or r["content_html"])
    return d


def api_stats(q):
    fid = _int(q, "fid", 0)
    c = _conn()
    try:
        if fid:
            n = c.execute("SELECT COUNT(*) FROM threads WHERE fid=?", (fid,)).fetchone()[0]
            wd = c.execute("SELECT COUNT(*) FROM threads WHERE fid=? AND content_text IS NOT NULL",
                           (fid,)).fetchone()[0]
            np = c.execute("SELECT COUNT(*) FROM posts WHERE tid IN (SELECT tid FROM threads WHERE fid=?)",
                           (fid,)).fetchone()[0]
        else:
            n = c.execute("SELECT COUNT(*) FROM threads").fetchone()[0]
            wd = c.execute("SELECT COUNT(*) FROM threads WHERE content_text IS NOT NULL").fetchone()[0]
            np = c.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        last = c.execute("SELECT ts, list_rows, new_threads, details_fetched, error "
                         "FROM sync_log ORDER BY id DESC LIMIT 1").fetchone()
        boards = []
        try:
            for b in c.execute("SELECT fid, name FROM boards ORDER BY fid").fetchall():
                bt = c.execute("SELECT COUNT(*) FROM threads WHERE fid=?", (b["fid"],)).fetchone()[0]
                boards.append({"fid": b["fid"], "name": b["name"] or str(b["fid"]), "threads": bt})
        except Exception:  # noqa: BLE001
            pass
        return {"threads": n, "with_detail": wd, "posts": np,
                "boards": boards, "last_sync": dict(last) if last else None}
    finally:
        c.close()


def api_threads(q):
    fid = _int(q, "fid", 0)
    limit = _int(q, "limit", 20, 1, 200)
    offset = _int(q, "offset", 0, 0)
    order = _s(q, "order", "tid_desc")
    order_sql = ORDERS.get(order, ORDERS["tid_desc"])
    kw = _s(q, "q")
    since = _s(q, "since")
    min_replies = _int(q, "min_replies", 0, 0)
    board = _s(q, "board")

    where, args = ["1=1"], []
    if fid:
        where.append("fid=?"); args.append(fid)
    if board:
        where.append("board=?"); args.append(board)
    if kw:
        where.append("(title LIKE ? OR content_text LIKE ?)"); args += [f"%{kw}%", f"%{kw}%"]
    if since:
        where.append("post_time >= ?"); args.append(since)
    if min_replies:
        where.append("replies >= ?"); args.append(min_replies)

    w = " AND ".join(where)
    c = _conn()
    try:
        total = c.execute(f"SELECT COUNT(*) FROM threads WHERE {w}", args).fetchone()[0]
        rows = c.execute(f"SELECT * FROM threads WHERE {w} ORDER BY {order_sql} LIMIT ? OFFSET ?",
                         args + [limit, offset]).fetchall()
        items = []
        for r in rows:
            d = _row(r, LIST_FIELDS)
            d["has_detail"] = bool(r["content_text"] or r["content_html"])
            items.append(d)
        return {"total": total, "limit": limit, "offset": offset, "order": order, "items": items}
    finally:
        c.close()


def api_thread(tid):
    c = _conn()
    try:
        r = c.execute("SELECT * FROM threads WHERE tid=?", (tid,)).fetchone()
        if not r:
            return None
        d = _row(r, DETAIL_FIELDS)
        d["has_detail"] = bool(r["content_text"] or r["content_html"])
        return d
    finally:
        c.close()


def api_posts(tid, q):
    limit = _int(q, "limit", 200, 1, 500)
    offset = _int(q, "offset", 0, 0)
    c = _conn()
    try:
        total = c.execute("SELECT COUNT(*) FROM posts WHERE tid=?", (tid,)).fetchone()[0]
        rows = c.execute(
            "SELECT pid, tid, author, author_uid, posted_at, content_text, is_first "
            "FROM posts WHERE tid=? ORDER BY is_first DESC, pid ASC LIMIT ? OFFSET ?",
            (tid, limit, offset)).fetchall()
        return {"tid": tid, "total": total, "items": [dict(r) for r in rows]}
    finally:
        c.close()


def api_latest(q):
    qq = dict(q)
    qq.setdefault("order", ["new_desc"])
    return api_threads(qq)


def api_search(q):
    qq = dict(q)
    if not _s(qq, "q"):
        return {"total": 0, "items": [], "error": "missing q"}
    qq.setdefault("order", ["replies_desc"])
    return api_threads(qq)


class Handler(BaseHTTPRequestHandler):
    server_version = "kanong-data/0.1"

    def log_message(self, fmt, *args):  # 静默日志
        if CFG and CFG.get("api_log", False):
            super().log_message(fmt, *args)

    def _send_html(self, text, code=200):
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        try:
            u = urlparse(self.path)
            path = u.path.rstrip("/") or "/"
            q = parse_qs(u.query)
            if path in ("/", "/ui", "/index.html"):
                self._send_html(_INDEX_HTML); return
            if path == "/api":
                self._send({"name": "kanong-data", "endpoints": [
                    "/health", "/stats", "/threads", "/threads/<tid>",
                    "/threads/<tid>/posts", "/latest", "/search?q="]})
                return
            if path == "/health":
                self._send({"ok": True, "db": os.path.basename(DB_PATH)}); return
            if path == "/stats":
                self._send(api_stats(q)); return
            if path == "/threads":
                self._send(api_threads(q)); return
            if path == "/latest":
                self._send(api_latest(q)); return
            if path == "/search":
                self._send(api_search(q)); return
            m = re.fullmatch(r"/threads/(\d+)/posts", path)
            if m:
                self._send(api_posts(int(m.group(1)), q)); return
            m = re.fullmatch(r"/threads/(\d+)", path)
            if m:
                d = api_thread(int(m.group(1)))
                if d is None:
                    self._send({"error": "not found"}, 404); return
                self._send(d); return
            self._send({"error": "not found"}, 404)
        except Exception as e:  # noqa: BLE001
            self._send({"error": str(e)}, 500)


def make_server(cfg, host="127.0.0.1", port=8000):
    """创建 HTTP 服务（不启动）。给 serve() 和 runner.run_all() 共用。"""
    global DB_PATH, CFG
    CFG = cfg
    DB_PATH = cfg["db"]
    if not os.path.exists(DB_PATH):
        raise SystemExit(f"db not found: {DB_PATH} (先跑一次 sync)")
    return ThreadingHTTPServer((host, port), Handler)


def serve(cfg, host="127.0.0.1", port=8000):
    srv = make_server(cfg, host, port)
    print(f"[api] 可视化页面  http://{host}:{port}/", flush=True)
    print(f"[api] JSON 接口   http://{host}:{port}/threads    db={DB_PATH}", flush=True)
    print("[api] GET /health /stats /threads /threads/<tid> /threads/<tid>/posts /latest /search?q=",
          flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[api] stop", flush=True)
    finally:
        srv.server_close()
