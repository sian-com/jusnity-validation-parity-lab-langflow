"""トークンの照合と、自動ログインのセッション。"""
import hmac
import secrets
import time

import settings

SESSION_SECONDS = 600
_sessions = {}


def _same(a, b):
    return bool(b) and hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def identify(header):
    """Authorization ヘッダーから役割（editor / viewer）を返す。無効なら None。"""
    scheme, _, value = (header or "").partition(" ")
    if scheme != "Bearer" or not value:
        return None
    if _same(value, settings.EDITOR_TOKEN):
        return "editor"
    if _same(value, settings.VIEWER_TOKEN):
        return "viewer"
    if _sessions.get(value, 0) > time.time():
        return "editor"
    return None


def issue_session():
    """資格情報を確かめずに、編集者のセッションを発行する（自動ログイン用）。"""
    session = secrets.token_urlsafe(24)
    _sessions[session] = time.time() + SESSION_SECONDS
    return session
