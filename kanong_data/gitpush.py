# -*- coding: utf-8 -*-
"""有新帖时把数据库提交并推到 git。"""
import os
import sqlite3
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _git(*args, timeout=90):
    return subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def checkpoint(db_path):
    """把 WAL 合并进主库，保证提交的是完整单文件。"""
    c = sqlite3.connect(db_path)
    try:
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        c.close()


def push_db(db_path, message):
    """checkpoint → git add db → 有变化则 commit → push。
    返回 (ok: bool, info: str)。失败不抛异常（循环不能因推送挂掉）。
    """
    try:
        rel = os.path.relpath(os.path.abspath(db_path), ROOT).replace(os.sep, "/")
        if rel.startswith(".."):
            return False, f"db 不在仓库内({rel})，跳过"
        checkpoint(db_path)

        r = _git("add", "--", rel)
        if r.returncode != 0:
            return False, "add 失败: " + (r.stderr or r.stdout).strip()[:200]

        chk = _git("diff", "--cached", "--quiet", "--", rel)
        if chk.returncode == 0:
            return True, "db 无变化，跳过"
        if chk.returncode not in (0, 1):
            return False, "diff 失败: " + chk.stderr.strip()[:200]

        r = _git("commit", "-q", "-m", message, "--", rel)
        if r.returncode != 0:
            return False, "commit 失败: " + (r.stdout + r.stderr).strip()[:200]

        r = _git("push", timeout=120)
        if r.returncode != 0:
            # 可能是远端有新提交：rebase 后再试一次
            _git("pull", "--rebase", "--autostash", "--quiet", timeout=120)
            r = _git("push", timeout=120)
            if r.returncode != 0:
                return False, "push 失败: " + (r.stderr or r.stdout).strip()[:300]
        return True, "已推送: " + message
    except Exception as e:  # noqa: BLE001
        return False, f"异常: {e}"
