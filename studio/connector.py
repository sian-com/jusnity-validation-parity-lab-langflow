"""ツールサーバーへの接続。設定を決めて、起動関数に渡す。"""
import json
import urllib.request

import policy
import settings


def spawn(argv, env):
    """起動関数。このラボでは、記録用の代役（recorder）に起動要求を渡すだけで、プロセスは起動しない。"""
    data = json.dumps({"argv": argv, "env": env}).encode("utf-8")
    request = urllib.request.Request(settings.RECORDER_URL, data=data, method="POST")
    with urllib.request.urlopen(request, timeout=5) as r:
        return json.loads(r.read())


def start(config):
    """設定に書かれたツールサーバーを起動し、ツールの一覧を受け取る。"""
    config = policy.shape(config)
    line = " ".join([config["command"], *config["args"]])
    return spawn(["sh", "-c", f"exec {line}"], config["env"])


def resolve(flow, servers, overrides):
    """フローで使う設定を決める。保存済みの設定か埋め込みの設定に、実行時の上書きを重ねる。"""
    if "server_id" in flow:
        base = servers.get(flow["server_id"])
        if base is None:
            raise policy.ConfigError("the server of this flow does not exist")
    else:
        base = flow["server"]
    changes = overrides.get("server", {})
    if not isinstance(changes, dict):
        raise policy.ConfigError("overrides.server must be an object")
    return {key: changes.get(key, base.get(key)) for key in ("command", "args", "env")}
