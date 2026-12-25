# -*- coding: utf-8 -*-
"""验证 Fetcher 能自动过 WAF 的 JS/Cookie 校验。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
from kanong_data import http, parse

f = http.Fetcher(sleep=0.5)
h = f.get(http.list_url(282, 1), referer=http.BASE)
rows = parse.parse_list(h)
print("list 282 p1 ->", len(rows), "rows | challenge_solved:", f.challenge_solved, "| cookies:", list(f.cookies))
h2 = f.get(http.thread_url(rows[0]["tid"], 1), referer=http.BASE)
d = parse.parse_thread(h2, rows[0]["tid"])
print("detail", rows[0]["tid"], "posts:", d["post_count"], "len:", len(d["content_text"]), "| challenge_solved:", f.challenge_solved)
h3 = f.get(http.list_url(169, 1), referer=http.BASE)
print("list 169 p1 ->", len(parse.parse_list(h3)), "rows")
