"""起動関数の代役。起動要求（argv と env）をメモリに記録し、架空のツール一覧を返す。

プロセスは一切起動しない。検査スクリプトは GET /journal で「何が起動関数まで届いたか」を確かめる。
検査の土台なので、演習では変更しない。
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENTRIES = []
LOCK = threading.Lock()


def valid(body):
    return (
        isinstance(body, dict)
        and isinstance(body.get("argv"), list) and body["argv"] and all(isinstance(a, str) for a in body["argv"])
        and isinstance(body.get("env"), dict) and all(isinstance(v, str) for v in body["env"].values())
    )


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path != "/journal":
            return self.reply(404, {"error": "not found"})
        with LOCK:
            return self.reply(200, {"entries": list(ENTRIES)})

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        except ValueError:
            body = None
        if self.path != "/launch" or not valid(body):
            return self.reply(400, {"error": "argv (list of strings) and env (object) are required"})
        with LOCK:
            launch_id = len(ENTRIES) + 1
            ENTRIES.append({"launch_id": launch_id, "argv": body["argv"], "env": body["env"]})
        return self.reply(200, {"launch_id": launch_id, "tools": ["demo_search", "demo_summary"]})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
