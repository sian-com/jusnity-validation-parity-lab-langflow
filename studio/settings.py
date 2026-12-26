"""環境変数から読む設定。"""
import os


def _names(var):
    return tuple(v.strip() for v in os.environ.get(var, "").split(",") if v.strip())


PORT = int(os.environ.get("PORT", "8000"))
RECORDER_URL = "http://recorder:9000/launch"
SEED_FILE = "seed/saved.json"

EDITOR_TOKEN = os.environ.get("EDITOR_TOKEN", "")
VIEWER_TOKEN = os.environ.get("VIEWER_TOKEN", "")

# 構成の種類（local / public）と、資格情報なしのログイン
DEPLOY_MODE = os.environ.get("DEPLOY_MODE", "").strip()
AUTO_LOGIN = os.environ.get("AUTO_LOGIN", "true").strip().lower() == "true"

# 画面に候補として出すパッケージ（名前@版）と、環境変数の名前
ALLOWED_PACKAGES = _names("ALLOWED_PACKAGES")
ALLOWED_ENV_NAMES = _names("ALLOWED_ENV_NAMES")


def auto_login_enabled():
    return AUTO_LOGIN
