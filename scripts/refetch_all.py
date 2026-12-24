# -*- coding: utf-8 -*-
"""把已抓详情的帖子标记为需要重新抓（改了清洗规则后用）。
用法: python scripts/refetch_all.py
"""
import os, sys, sqlite3

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db = os.path.join(root, "data", "kanong.db")
conn = sqlite3.connect(db)
conn.execute("UPDATE threads SET content_html=NULL, content_text=NULL, detail_replies_seen=NULL")
conn.execute("DELETE FROM posts")
conn.commit()
print("reset done:", conn.total_changes)
conn.close()
