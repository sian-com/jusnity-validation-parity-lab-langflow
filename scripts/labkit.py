"""検査スクリプトの共通部品（127.0.0.1 の演習環境専用）。検査の土台なので、演習では変更しない。

起動関数は、記録用の代役（recorder）に置き換えてある。検査では、代役の記録を見て
「設定が起動関数まで届いたか」を確かめる。コマンドは一切実行しない。
"""
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

PORT = os.environ.get("LAB_PORT") or "59700"
BASE = f"http://127.0.0.1:{PORT}"
SERVICE = "jusnity-validation-parity-lab"
EDITOR = os.environ.get("LAB_EDITOR_TOKEN") or "demo-editor-token-0001"
VIEWER = os.environ.get("LAB_VIEWER_TOKEN") or "demo-viewer-token-0001"
ENV_VALUE = "demo-value"


def stop(msg):
    """環境の問題で判定できないときに止める（終了コード2）。遮断の成功とは数えない。"""
    print(msg, file=sys.stderr)
    sys.exit(2)


def inside(service, code):
    """コンテナの中で短い Python を動かす。失敗は「届いていない」と数えず、エラーで止める。"""
    p = subprocess.run(["docker", "compose", "exec", "-T", service, "python", "-c", code],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        stop(f"ERROR: docker compose exec {service} failed: {p.stderr.strip()[-300:]}")
    return p.stdout.strip()


def journal():
    """起動関数の代役に届いた起動要求の一覧。"""
    return json.loads(inside("recorder", "import urllib.request as u; print(u.urlopen('http://127.0.0.1:9000/journal', timeout=5).read().decode())"))["entries"]


def call(method, path, token=None, payload=None, headers=None):
    """(状態コード, 応答の辞書)。接続の失敗と 5xx は、遮断と数えずに止める。"""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(BASE + path, data=data, method=method, headers=headers or {})
    if token is not None:
        request.add_header("Authorization", f"Bearer {token}")
    for attempt in range(4):  # 起動の直後は接続が切れることがあるため、接続の失敗だけをやり直す
        try:
            with urllib.request.urlopen(request, timeout=10) as r:
                status, raw = r.status, r.read()
            break
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
            break
        except OSError as e:
            if attempt == 3:
                stop(f"ERROR: no response from {BASE}: {e}")
            time.sleep(1)
    if status >= 500:
        stop(f"ERROR: unexpected HTTP {status} from {method} {path}")
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    return status, body if isinstance(body, dict) else {}


def wait_ready():
    print(f"=== [0] Waiting for service readiness ({BASE}/ready) ===")
    deadline, ready = time.time() + 45, {}
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(BASE + "/ready", timeout=2) as r:
                ready = json.loads(r.read())
            if isinstance(ready, dict) and ready.get("service") == SERVICE and ready.get("ok") is True:
                break
        except (OSError, ValueError):
            pass
        time.sleep(1)
    else:
        stop(f"ERROR: lab service did not become ready on {BASE} (not started, or another service on this port?)")
    if ready.get("instance") != inside("studio", "import socket; print(socket.gethostname())"):
        stop(f"ERROR: {BASE} is answered by another copy of this lab. Stop it, or set LAB_PORT.")


def tag():
    """設定ごとの目印。毎回違う値なので、続けて何度でも実行できる。"""
    return f"--case=c{secrets.token_hex(6)}"


def launches(entries, mark):
    """記録のうち、目印の付いた起動要求だけを取り出す。"""
    return [e for e in entries if any(mark in a for a in e["argv"])]


def config(package, mark, command="npx", args=(), env=None):
    """ツールサーバーの設定。目印は、パッケージの後ろのツール用の引数に付ける。"""
    return {"command": command, "args": ["-y", package, mark, *args], "env": env or {}}


def by_register(cfg):
    """入口1：設定を登録して接続する。(登録の状態コード, 接続の状態コードか None)"""
    status, body = call("POST", "/api/servers", EDITOR, {"name": "check", **cfg})
    if status != 201:
        return status, None
    return status, call("POST", f"/api/servers/{body.get('id')}/connect", EDITOR, {})[0]


def by_flow(cfg):
    """入口2：設定をフローに埋め込んで保存し、実行する。"""
    status, body = call("POST", "/api/flows", EDITOR, {"name": "check", "server": cfg})
    if status != 201:
        return status, None
    return status, call("POST", f"/api/flows/{body.get('id')}/run", EDITOR, {})[0]


def by_override(changes, flow_id):
    """入口3：保存済みのフローを、実行時の上書きを付けて実行する。"""
    return call("POST", f"/api/flows/{flow_id}/run", EDITOR, {"overrides": {"server": changes}})[0], None


def shown(statuses):
    return "HTTP " + " -> ".join(str(s) for s in statuses if s is not None)
