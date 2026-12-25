# -*- coding: utf-8 -*-
"""极简 HTTP 客户端：stdlib only，带重试 + 礼貌限速 + 站点 JS/Cookie 校验自动过。"""
import re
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

# 站点 WAF 的访问验证页（HTTP 403 + X-KN-Check: js），形如:
#   var pass="xxxx".split("").reverse().join("");
#   document.cookie="knjs25="+pass+"; Path=/; Max-Age=1800; ...";
# 逆序算出 pass 写进 cookie 再请求就能过。
_CHAL_PASS = re.compile(r'var\s+pass\s*=\s*"([^"]+)"')
_CHAL_NAME = re.compile(r'document\.cookie\s*=\s*"([A-Za-z0-9_]+)\s*=\s*"\s*\+\s*pass')


class Fetcher:
    """带最小间隔的抓取器，所有请求串行，避免打爆对方站点。"""

    def __init__(self, sleep=0.4, timeout=20, retries=3, ratelimit_wait=8.0):
        self.sleep = sleep
        self.timeout = timeout
        self.retries = retries
        self.ratelimit_wait = ratelimit_wait
        self._last = 0.0
        self.cookies = {}          # WAF 校验拿到的 cookie，后续请求带上
        self.challenge_solved = 0  # 统计: 过了几次验证

    def _pace(self):
        wait = self.sleep - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def _cookie_header(self):
        return "; ".join(f"{k}={v}" for k, v in self.cookies.items())

    def _solve_challenge(self, body):
        """从验证页里还原 cookie。成功返回 True。"""
        mp = _CHAL_PASS.search(body)
        mn = _CHAL_NAME.search(body)
        if mp and mn and "reverse" in body:
            self.cookies[mn.group(1)] = mp.group(1)[::-1]
            self.challenge_solved += 1
            return True
        return False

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
        for i in range(self.retries + 2):
            self._pace()
            if self.cookies:
                hdr["Cookie"] = self._cookie_header()
            try:
                req = urllib.request.Request(url, headers=hdr)
                with urllib.request.urlopen(req, timeout=self.timeout, context=_ctx) as r:
                    raw = r.read()
                return raw.decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                last = e
                if e.code == 403:
                    try:
                        body = e.read().decode("utf-8", "replace")
                    except Exception:  # noqa: BLE001
                        body = ""
                    if self._solve_challenge(body):
                        continue  # 立刻带 cookie 重试，不算退避
                if e.code in (429, 503):
                    # 被站点限流：等久一点再试
                    try:
                        wait = float(e.headers.get("Retry-After") or 0)
                    except Exception:  # noqa: BLE001
                        wait = 0
                    time.sleep(wait if wait > 0 else self.ratelimit_wait * (i + 1))
                else:
                    time.sleep(1.0 * (i + 1))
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
