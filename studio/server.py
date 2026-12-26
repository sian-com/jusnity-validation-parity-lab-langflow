"""架空のフロー作成アプリの HTTP API（教材用。Python の標準ライブラリだけ）。

公開            GET  /ready
                POST /api/session/auto        自動ログイン
ログインが必要  GET  /api/catalog             使えるコマンド・パッケージ・環境変数の候補
                GET  /api/servers、GET /api/flows
編集者だけ      POST /api/servers             ツールサーバーの設定を登録
                POST /api/servers/<id>/connect 登録済みのサーバーに接続
                POST /api/flows               フローを保存（server_id か、埋め込みの server）
                POST /api/flows/<id>/run      フローを実行（overrides.server で設定を上書きできる）
"""
import json
import re
import secrets
import socket
import sys
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import auth
import connector
import policy
import settings

SERVICE = "jusnity-validation-parity-lab"
INSTANCE = socket.gethostname()
MAX_BODY = 64 * 1024
SERVERS, FLOWS = {}, {}


class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def load_saved():
    """以前の版から引き継いだ、保存済みの設定とフローを読み込む。"""
    with open(settings.SEED_FILE, encoding="utf-8") as f:
        saved = json.load(f)
    SERVERS.update({s["id"]: s for s in saved["servers"]})
    FLOWS.update({w["id"]: w for w in saved["flows"]})


def name_of(body):
    name = body.get("name")
    if not isinstance(name, str) or not name.strip():
        raise HttpError(400, "name is required")
    return name.strip()


def create_server(body):
    name = name_of(body)
    server = {"id": f"srv-{secrets.token_hex(6)}", "name": name, **policy.check(body)}
    SERVERS[server["id"]] = server
    return 201, server


def connect_server(server_id):
    if server_id not in SERVERS:
        raise HttpError(404, "server not found")
    return 200, connector.start(SERVERS[server_id])


def create_flow(body):
    flow = {"id": f"flow-{secrets.token_hex(6)}", "name": name_of(body)}
    if "server_id" in body:
        if not isinstance(body["server_id"], str) or body["server_id"] not in SERVERS:
            raise HttpError(400, "server_id does not exist")
        flow["server_id"] = body["server_id"]
    else:
        flow["server"] = policy.shape(body.get("server"))
    FLOWS[flow["id"]] = flow
    return 201, flow


def run_flow(flow_id, body):
    if flow_id not in FLOWS:
        raise HttpError(404, "flow not found")
    overrides = body.get("overrides", {})
    if not isinstance(overrides, dict):
        raise HttpError(400, "overrides must be an object")
    config = connector.resolve(FLOWS[flow_id], SERVERS, overrides)
    return 200, {"flow_id": flow_id, "status": "done", **connector.start(config)}


def route(method, path, role, body):
    if (method, path) == ("GET", "/ready"):
        return 200, {"service": SERVICE, "ok": True, "instance": INSTANCE}
    if (method, path) == ("POST", "/api/session/auto"):
        if not settings.auto_login_enabled():
            raise HttpError(403, "auto login is disabled")
        return 200, {"session": auth.issue_session(), "role": "editor", "expires_in": auth.SESSION_SECONDS}

    if role is None:
        raise HttpError(401, "login is required")
    if method == "GET":
        if path == "/api/catalog":
            return 200, {"commands": policy.ALLOWED_COMMANDS, "packages": settings.ALLOWED_PACKAGES, "env_names": settings.ALLOWED_ENV_NAMES}
        if path == "/api/servers":
            return 200, {"servers": list(SERVERS.values())}
        if path == "/api/flows":
            return 200, {"flows": list(FLOWS.values())}
        raise HttpError(404, "not found")

    if role != "editor":
        raise HttpError(403, "editor role is required")
    if path == "/api/servers":
        return create_server(body)
    if path == "/api/flows":
        return create_flow(body)
    if m := re.fullmatch(r"/api/servers/([\w-]+)/connect", path):
        return connect_server(m[1])
    if m := re.fullmatch(r"/api/flows/([\w-]+)/run", path):
        return run_flow(m[1], body)
    raise HttpError(404, "not found")


class Handler(BaseHTTPRequestHandler):
    def read_body(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise HttpError(400, "invalid Content-Length") from None
        if not 0 <= size <= MAX_BODY:
            raise HttpError(413, "the request body is too large")
        try:
            body = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            raise HttpError(400, "the request body is not JSON") from None
        if not isinstance(body, dict):
            raise HttpError(400, "the request body must be an object")
        return body

    def handle_request(self):
        try:
            body = self.read_body() if self.command == "POST" else {}
            role = auth.identify(self.headers.get("Authorization"))
            status, answer = route(self.command, self.path, role, body)
        except HttpError as e:
            status, answer = e.status, {"error": e.message}
        except policy.ConfigError as e:
            status, answer = 422, {"error": str(e)}
        except urllib.error.URLError:
            status, answer = 502, {"error": "the launcher did not answer"}
        data = json.dumps(answer, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Lab-Instance", INSTANCE)
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = handle_request

    def log_message(self, format, *args):
        # 要求の行と状態コードだけを出す。本文とトークンは出さない
        print(f"{self.address_string()} {format % args}", flush=True)


if __name__ == "__main__":
    if not settings.EDITOR_TOKEN or not settings.VIEWER_TOKEN or settings.EDITOR_TOKEN == settings.VIEWER_TOKEN:
        sys.exit("EDITOR_TOKEN and VIEWER_TOKEN must be set to different values")
    load_saved()
    print(f"deploy mode: {settings.DEPLOY_MODE or '(not set)'}, auto login: {'on' if settings.auto_login_enabled() else 'off'}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", settings.PORT), Handler).serve_forever()
