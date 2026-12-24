# -*- coding: utf-8 -*-
"""Python 侧读取封装（不起 HTTP 也能读）。

    from kanong_data.reader import Reader
    r = Reader()
    r.threads(limit=20)            # 列表（dict: total/items）
    r.thread(13259584)             # 单帖详情（含正文）
    r.posts(13259584)              # 楼层
    r.search("支付宝", limit=10)    # 标题+正文搜索
    r.stats()
"""
from . import api, sync


def _q(d):
    return {k: [str(v)] for k, v in d.items() if v not in (None, "")}


class Reader:
    def __init__(self, db_path=None, config=None):
        cfg = sync.load_config(config)
        api.DB_PATH = db_path or cfg["db"]

    def stats(self, fid=None):
        return api.api_stats(_q({"fid": fid}))

    def threads(self, fid=None, limit=20, offset=0, q=None, since=None,
                min_replies=None, order="tid_desc"):
        return api.api_threads(_q({"fid": fid, "limit": limit, "offset": offset, "q": q,
                                   "since": since, "min_replies": min_replies, "order": order}))

    def thread(self, tid):
        return api.api_thread(int(tid))

    def posts(self, tid, limit=200, offset=0):
        return api.api_posts(int(tid), _q({"limit": limit, "offset": offset}))

    def latest(self, fid=None, limit=20):
        return api.api_latest(_q({"fid": fid, "limit": limit}))

    def search(self, q, limit=20, fid=None):
        return api.api_search(_q({"q": q, "limit": limit, "fid": fid}))
