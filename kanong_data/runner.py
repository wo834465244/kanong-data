# -*- coding: utf-8 -*-
"""单进程模式：API 服务（线程） + 抓取循环（主线程） 一起跑。"""
import threading

from . import api, sync


def run_all(cfg, host="127.0.0.1", port=8000, log_file=None, interval=None):
    srv = api.make_server(cfg, host, port)
    th = threading.Thread(target=srv.serve_forever, name="api-server", daemon=True)
    th.start()
    print(f"[api] 可视化页面 http://{host}:{port}/   单进程模式 (pid 相同)", flush=True)
    try:
        sync.run_loop(cfg, interval=interval, log_file=log_file)
    except KeyboardInterrupt:
        print("\n[run] Ctrl+C 退出", flush=True)
    finally:
        srv.shutdown()
        srv.server_close()
        print("[run] api 已关闭", flush=True)
