# -*- coding: utf-8 -*-
"""极简 HTTP 客户端：stdlib only，带重试 + 礼貌限速。"""
import ssl
import time
import urllib.request
import urllib.error

BASE = "https://www.51kanong.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

_ctx = ssl.create_default_context()
_ctx.check_hostname = False
_ctx.verify_mode = ssl.CERT_NONE


class Fetcher:
    """带最小间隔的抓取器，所有请求串行，避免打爆对方站点。"""

    def __init__(self, sleep=0.4, timeout=20, retries=3):
        self.sleep = sleep
        self.timeout = timeout
        self.retries = retries
        self._last = 0.0

    def _pace(self):
        wait = self.sleep - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def get(self, url, referer=None):
        hdr = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Connection": "close",
        }
        if referer:
            hdr["Referer"] = referer
        last = None
        for i in range(self.retries):
            self._pace()
            try:
                req = urllib.request.Request(url, headers=hdr)
                with urllib.request.urlopen(req, timeout=self.timeout, context=_ctx) as r:
                    raw = r.read()
                return raw.decode("utf-8", "replace")
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(1.0 * (i + 1))
        raise last


def list_url(fid, page=1, orderby=None):
    if orderby:
        return f"{BASE}/forum.php?mod=forumdisplay&fid={fid}&filter=&orderby={orderby}&page={page}"
    return f"{BASE}/yh-{fid}-{page}.htm"


def thread_url(tid, page=1):
    return f"{BASE}/xyk-{tid}-{page}.htm"
