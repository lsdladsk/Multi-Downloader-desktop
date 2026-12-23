"""Electron 桌面版后端进程入口：标准输入输出上的 JSON 行协议。

Electron 主进程启动本脚本作为子进程：
    请求  {"id": 1, "method": "get_settings", "args": []}
    响应  {"id": 1, "result": {...}}     或   {"id": 1, "ok": false, "error": "..."}
    就绪  {"ready": true, "pid": 123, "init_error": null}

每个请求在独立线程执行，poll_events 不被其它长耗时调用（AI 请求、清空目录等）堵住；
所有协议输出只走 dup 出来的原始 stdout，其它 print 全部改到 stderr，避免污染通道。
"""

import json
import os
import sys
import threading
import traceback

# 先把协议通道单独保存一份，再把 sys.stdout 指到 stderr；旧业务里的 print 不会破坏协议
try:
    _PROTO_OUT = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1, newline="\n")
except Exception:
    _PROTO_OUT = sys.stdout
sys.stdout = sys.stderr
for stream, kwargs in ((sys.stdin, {"encoding": "utf-8", "errors": "replace"}),
                       (sys.stderr, {"encoding": "utf-8", "errors": "replace"})):
    try:
        stream.reconfigure(**kwargs)
    except Exception:
        pass

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

_WRITE_LOCK = threading.Lock()


def _send(payload):
    try:
        line = json.dumps(payload, ensure_ascii=False, default=str)
    except Exception as exc:
        line = json.dumps({"id": payload.get("id"), "ok": False, "error": "序列化失败：%s" % exc})
    with _WRITE_LOCK:
        try:
            _PROTO_OUT.write(line + "\n")
            _PROTO_OUT.flush()
        except Exception:
            pass


def _safe_say(text):
    try:
        sys.stderr.write(str(text) + "\n")
        sys.stderr.flush()
    except Exception:
        pass


def main():
    bridge = None
    boot_error = None
    try:
        from backend.desktop_bridge import DesktopBridge
        bridge = DesktopBridge()
        boot_error = bridge.init_error
    except Exception as exc:
        boot_error = "%s: %s" % (type(exc).__name__, exc)
        traceback.print_exc()

    _send({"ready": True, "pid": os.getpid(), "init_error": boot_error})

    def handle(req):
        rid = req.get("id")
        method = str(req.get("method") or "")
        args = req.get("args")
        if args is None:
            args = []
        if not isinstance(args, list):
            args = [args]
        if bridge is None:
            _send({"id": rid, "ok": False, "error": "后端启动失败：%s" % (boot_error or "未知错误")})
            return
        if not method or method.startswith("_") or method in ("_emit", "_put", "_init_legacy"):
            _send({"id": rid, "ok": False, "error": "接口不存在：%s" % method})
            return
        fn = getattr(bridge, method, None)
        if not callable(fn):
            _send({"id": rid, "ok": False, "error": "接口不存在：%s" % method})
            return
        try:
            result = fn(*args)
            if result is None:
                result = {"ok": True}
            _send({"id": rid, "result": result})
        except TypeError as exc:
            _send({"id": rid, "ok": False, "error": "参数不匹配：%s" % exc})
        except Exception as exc:
            traceback.print_exc()
            _send({"id": rid, "ok": False, "error": "%s: %s" % (type(exc).__name__, exc)})

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        if not isinstance(req, dict):
            continue
        if req.get("method") == "__ping__":
            _send({"id": req.get("id"), "result": {"ok": True, "pong": True}})
            continue
        threading.Thread(target=handle, args=(req,), daemon=True).start()

    _safe_say("[backend] stdin closed, exiting")


if __name__ == "__main__":
    main()
