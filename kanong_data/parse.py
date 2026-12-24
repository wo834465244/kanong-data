# -*- coding: utf-8 -*-
"""Discuz! X3.4 页面解析：帖子列表 + 帖子明细。"""
import re
import html as _html

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def strip_tags(s, sep=" "):
    s = TAG_RE.sub(sep, s)
    s = _html.unescape(s)
    return WS_RE.sub(" ", s).strip()


def html_to_text(s):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</(p|div|tr|li|blockquote|h\d)>", "\n", s)
    s = re.sub(r"(?i)<[^>]+>", "", s)
    s = _html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def clean_content_html(s):
    """去掉样式块、APP 二维码挂件等噪声。"""
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", s)
    s = re.sub(r'(?is)<div class="mag_viewthread".*?</div>', "", s)
    # 站点插件“更多帖子推荐”会塞进正文，剔掉
    s = re.sub(r'(?is)<ul class="suggestlog_list">.*?</ul>', "", s)
    s = re.sub(r'(?is)<div class="suggestlog">\s*<div class="suggestlog_title_style0">.*?</div>\s*</div>', "", s)
    return s.strip()


# ---------------------------------------------------------------- 列表页

def parse_board_name(htmltext):
    """从列表页 <title>【羊毛交流】·卡农论坛</title> 取版块名。"""
    m = re.search(r"<title>(.*?)</title>", htmltext, re.S)
    if not m:
        return ""
    t = _html.unescape(m.group(1)).strip()
    m2 = re.search(r"【(.*?)】", t)
    return (m2.group(1) if m2 else t).strip()


def parse_list(htmltext):
    """解析 forumdisplay 页面，返回帖子列表（每页通常 20 条）。"""
    out = []
    blocks = re.split(r'<tbody id="normalthread_(\d+)"', htmltext)[1:]
    for tid_s, block in zip(blocks[0::2], blocks[1::2]):
        tid = int(tid_s)
        m = re.search(r'<a href="([^"]+)"[^>]*class="s xst"[^>]*>(.*?)</a>', block, re.S)
        if not m:
            continue
        turl = m.group(1)
        title = strip_tags(m.group(2))
        full_url = turl if turl.startswith("http") else ("https://www.51kanong.com/" + turl.lstrip("./"))

        author = author_uid = ""
        ma = re.search(r'<a href="s-uid-(\d+)\.htm"[^>]*>([^<]+)</a>', block)
        if ma:
            author_uid = int(ma.group(1))
            author = _html.unescape(ma.group(2)).strip()

        post_time = ""
        mt = re.search(r'<span class="xi1">\s*([^<]+?)\s*</span>', block)
        if mt:
            post_time = mt.group(1).strip()

        last_author = ""
        mu = re.search(r'<a href="s-username-[^"]+"[^>]*>([^<]+)</a>', block)
        if mu:
            last_author = _html.unescape(mu.group(1)).strip()

        last_time = ""
        # 注意: 块里还有 "New" 链接也指向 >lastpost, 只取日期时间那个
        ml = re.search(r'goto=lastpost[^"]*"[^>]*>\s*(\d{4}-\d{1,2}-\d{1,2}[^<]*)</a>', block)
        if ml:
            last_time = ml.group(1).strip()

        views = replies = None
        mv = re.search(r'<span class="view">.*?(\d+)\s*</span>', block, re.S)
        if mv:
            views = int(mv.group(1))
        mr = re.search(r'<span class="reply">.*?<a[^>]*>(\d+)</a>', block, re.S)
        if mr:
            replies = int(mr.group(1))

        out.append({
            "tid": tid,
            "title": title,
            "url": full_url,
            "author": author,
            "author_uid": author_uid,
            "post_time": post_time,
            "last_reply_user": last_author,
            "last_reply_time": last_time,
            "replies": replies,
            "views": views,
            "is_new": ("class=\"xi1\">New" in block) or ("fa-new" in block),
        })
    return out


# ---------------------------------------------------------------- 详情页

def parse_thread(htmltext, tid=None):
    """解析 viewthread 页面：首帖 + 本页所有回复楼层。"""
    m = re.search(r'<span id="thread_subject">(.*?)</span>', htmltext, re.S)
    title = strip_tags(m.group(1)) if m else ""
    if not title:
        m = re.search(r"<title>(.*?)</title>", htmltext, re.S)
        title = strip_tags(m.group(1)) if m else ""

    # 每个楼层从 <div id="post_<pid>" 开始
    starts = [(mm.start(), int(mm.group(1)))
              for mm in re.finditer(r'id="post_(\d+)"', htmltext)]
    posts = []
    for idx, (pos, pid) in enumerate(starts):
        end = starts[idx + 1][0] if idx + 1 < len(starts) else len(htmltext)
        block = htmltext[pos:end]

        au = re.search(r'<span class="mln">(.*?)</span>', block, re.S)
        author = strip_tags(au.group(1)) if au else ""
        uid = ""
        mu = re.search(r'home\.php\?mod=space&uid=(\d+)', block)
        if mu:
            uid = int(mu.group(1))
        pt = re.search(r'<em id="authorposton%d">([^<]*)</em>' % pid, block)
        posted_at = pt.group(1).strip() if pt else ""

        cm = re.search(r'id="postmessage_%d"[^>]*>(.*?)</td>' % pid, block, re.S)
        chtml = clean_content_html(cm.group(1)) if cm else ""
        ctext = html_to_text(chtml)

        posts.append({
            "pid": pid,
            "tid": tid,
            "author": author,
            "author_uid": uid,
            "posted_at": posted_at,
            "content_text": ctext,
            "content_html": chtml,
            "images": re.findall(r'<img[^>]+src="([^"]+)"', chtml),
            "is_first": 0,
        })

    if posts:
        posts[0]["is_first"] = 1
    first = posts[0] if posts else {}
    return {
        "tid": tid,
        "title": title,
        "post_count": len(posts),
        "posts": posts,
        "content_text": first.get("content_text", ""),
        "content_html": first.get("content_html", ""),
        "images": first.get("images", []),
        "author": first.get("author", ""),
        "author_uid": first.get("author_uid", ""),
        "post_time": first.get("posted_at", ""),
    }
