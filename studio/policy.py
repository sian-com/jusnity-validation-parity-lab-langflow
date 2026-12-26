"""ツールサーバーの設定（command・args・env）の検査。"""

ALLOWED_COMMANDS = ("npx", "uvx")
BLOCKED_ENV_NAMES = ("LD_PRELOAD", "PATH")


class ConfigError(ValueError):
    """受け付けられない設定。"""


def shape(raw):
    """形だけを確かめ、必要な項目を写し取る。"""
    if not isinstance(raw, dict):
        raise ConfigError("server must be an object")
    command, args, env = raw.get("command"), raw.get("args", []), raw.get("env", {})
    if not isinstance(command, str) or not command:
        raise ConfigError("command must be a string")
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise ConfigError("args must be a list of strings")
    if not isinstance(env, dict) or not all(isinstance(v, str) for v in env.values()):
        raise ConfigError("env must be an object of strings")
    return {"command": command, "args": list(args), "env": dict(env)}


def check(config):
    """登録できる設定かを確かめる。"""
    config = shape(config)
    if config["command"] not in ALLOWED_COMMANDS:
        raise ConfigError("command is not allowed")
    for name in config["env"]:
        if name.upper() in BLOCKED_ENV_NAMES:
            raise ConfigError("environment variable is not allowed")
    return config
