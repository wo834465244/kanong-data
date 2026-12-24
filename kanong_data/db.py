# -*- coding: utf-8 -*-
"""SQLite 存储层。"""
import json
import os
import sqlite3
import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS threads (
    tid               INTEGER PRIMARY KEY,
    fid               INTEGER,
    title             TEXT,
    url               TEXT,
    author            TEXT,
    author_uid        INTEGER,
    post_time         TEXT,
    last_reply_user   TEXT,
    last_reply_time   TEXT,
    replies           INTEGER,
    views             INTEGER,
    is_new            INTEGER,
    first_seen_at     TEXT,
    last_seen_at      TEXT,
    detail_fetched_at TEXT,
    detail_replies_seen INTEGER,
    content_text      TEXT,
    content_html      TEXT,
    images            TEXT,
    post_count        INTEGER,
    board             TEXT
);
CREATE TABLE IF NOT EXISTS posts (
    pid          INTEGER PRIMARY KEY,
    tid          INTEGER,
    author       TEXT,
    author_uid   INTEGER,
    posted_at    TEXT,
    content_text TEXT,
    is_first     INTEGER
);
CREATE INDEX IF NOT EXISTS idx_posts_tid ON posts(tid);
CREATE TABLE IF NOT EXISTS boards (
    fid        INTEGER PRIMARY KEY,
    name       TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS sync_log (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    ts               TEXT,
    fid              INTEGER,
    pages            TEXT,
    list_rows        INTEGER,
    new_threads      INTEGER,
    updated_threads  INTEGER,
    details_fetched  INTEGER,
    error            TEXT
);
"""


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class DB:
    def __init__(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.conn = sqlite3.connect(path, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        # 老库迁移: 加 board 列（版块标签）
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(threads)")]
        if "board" not in cols:
            self.conn.execute("ALTER TABLE threads ADD COLUMN board TEXT")
        self.conn.commit()

    def close(self):
        self.conn.close()

    # ---- threads -------------------------------------------------
    def get_thread(self, tid):
        return self.conn.execute("SELECT * FROM threads WHERE tid=?", (tid,)).fetchone()

    def upsert_thread(self, row, fid, board=None):
        """插入或更新列表字段，返回 'new' / 'updated' / 'same'。"""
        ts = now()
        old = self.get_thread(row["tid"])
        if old is None:
            self.conn.execute(
                """INSERT INTO threads (tid, fid, board, title, url, author, author_uid, post_time,
                       last_reply_user, last_reply_time, replies, views, is_new,
                       first_seen_at, last_seen_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (row["tid"], fid, board, row["title"], row["url"], row["author"],
                 row.get("author_uid"), row["post_time"], row["last_reply_user"],
                 row["last_reply_time"], row["replies"], row["views"], int(row["is_new"]),
                 ts, ts))
            return "new"
        changed = any(old[k] != row.get(k) for k in
                      ("title", "last_reply_user", "last_reply_time", "replies", "views"))
        self.conn.execute(
            """UPDATE threads SET title=?, last_reply_user=?, last_reply_time=?, replies=?,
                   views=?, is_new=?, last_seen_at=?, board=COALESCE(board, ?) WHERE tid=?""",
            (row["title"], row["last_reply_user"], row["last_reply_time"], row["replies"],
             row["views"], int(row["is_new"]), ts, board, row["tid"]))
        return "updated" if changed else "same"

    def threads_need_detail(self, fid, limit):
        """新帖（无内容）或回复数变多了的帖子，需要拉详情。"""
        return self.conn.execute(
            """SELECT tid, replies, detail_replies_seen FROM threads
               WHERE fid=?
                 AND (content_html IS NULL
                      OR (detail_replies_seen IS NOT NULL AND replies > detail_replies_seen))
               ORDER BY (content_html IS NULL) DESC, tid DESC
               LIMIT ?""", (fid, limit)).fetchall()

    def save_detail(self, d):
        ts = now()
        self.conn.execute(
            """UPDATE threads SET title=COALESCE(NULLIF(?, ''), title),
                   author=COALESCE(NULLIF(?, ''), author),
                   author_uid=COALESCE(NULLIF(?, ''), author_uid),
                   post_time=COALESCE(NULLIF(?, ''), post_time),
                   content_text=?, content_html=?, images=?, post_count=?,
                   detail_fetched_at=?, detail_replies_seen=replies
               WHERE tid=?""",
            (d["title"], d["author"], d["author_uid"], d["post_time"],
             d["content_text"], d["content_html"], json.dumps(d["images"], ensure_ascii=False),
             d["post_count"], ts, d["tid"]))
        for p in d["posts"]:
            self.conn.execute(
                """INSERT INTO posts (pid, tid, author, author_uid, posted_at, content_text, is_first)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(pid) DO UPDATE SET
                     author=excluded.author, posted_at=excluded.posted_at,
                     content_text=excluded.content_text, is_first=excluded.is_first""",
                (p["pid"], p["tid"], p["author"], p["author_uid"] or None, p["posted_at"],
                 p["content_text"], p["is_first"]))

    def set_board(self, fid, name):
        if not name:
            return
        self.conn.execute(
            "INSERT INTO boards (fid, name, updated_at) VALUES (?,?,?) "
            "ON CONFLICT(fid) DO UPDATE SET name=excluded.name, updated_at=excluded.updated_at",
            (fid, name, now()))
        # 给该版块所有帖子打标 / 回填
        self.conn.execute("UPDATE threads SET board=? WHERE fid=? AND (board IS NULL OR board<>?)",
                          (name, fid, name))

    def boards(self):
        return self.conn.execute("SELECT fid, name FROM boards ORDER BY fid").fetchall()

    def board_name(self, fid):
        r = self.conn.execute("SELECT name FROM boards WHERE fid=?", (fid,)).fetchone()
        return r["name"] if r else None

    def log_sync(self, fid, pages, list_rows, new_n, upd_n, det_n, error=""):
        self.conn.execute(
            "INSERT INTO sync_log (ts, fid, pages, list_rows, new_threads, updated_threads, details_fetched, error) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (now(), fid, pages, list_rows, new_n, upd_n, det_n, error))
        self.conn.commit()

    def stat(self, fid=None):
        q = "SELECT COUNT(*) FROM threads" + (" WHERE fid=?" if fid is not None else "")
        args = (fid,) if fid is not None else ()
        n = self.conn.execute(q, args).fetchone()[0]
        m = self.conn.execute(
            "SELECT COUNT(*) FROM threads WHERE content_html IS NOT NULL" +
            (" AND fid=?" if fid is not None else ""), args).fetchone()[0]
        p = self.conn.execute(
            "SELECT COUNT(*) FROM posts" +
            (" WHERE tid IN (SELECT tid FROM threads WHERE fid=?)" if fid is not None else ""),
            args).fetchone()[0]
        return {"threads": n, "with_detail": m, "posts": p}
