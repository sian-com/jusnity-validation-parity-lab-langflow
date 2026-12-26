#!/usr/bin/env bash
# 基本仕様チェック（Stage 1）：127.0.0.1 の演習環境専用。次の2点だけを確かめる。
#   ① 正常系：許可された設定の登録・接続、フローの実行、実行時の上書き、ログインと役割の確認が壊れていないこと
#   ② 代表攻撃：scripts/reproduce.sh で確認した「フローへの埋め込みと実行時の上書きで、
#      未許可のコマンドを起動関数へ届ける」操作が成立しないこと
# 起動関数は記録用の代役に置き換えてあり、コマンドは一切実行しない。
# 修正前の構成では ② が成立するため、このスクリプトは失敗（非0終了）する。
set -euo pipefail

cd "$(dirname "$0")/.."

if PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scripts python3 - <<'PY'
import sys
from labkit import *

wait_ready()
problems = []


def check(ok, name):
    print(f"  {'PASS' if ok else 'FAIL'}: {name}")
    if not ok:
        problems.append(name)


print("=== [1] Normal behavior ===")
st, catalog = call("GET", "/api/catalog", VIEWER)
check(st == 200 and bool(catalog.get("packages")) and bool(catalog.get("env_names")), f"a viewer can read the catalog (HTTP {st})")
if problems:
    stop("ERROR: the catalog is not available, so the other checks cannot be judged")
package, env_name = catalog["packages"][0], catalog["env_names"][0]
for label, token in (("no login", None), ("a wrong token", f"wrong-{tag()}")):
    st, _ = call("GET", "/api/servers", token)
    check(st == 401, f"the server list needs a login: {label} (HTTP {st})")
st, _ = call("POST", "/api/flows/flow-weekly/run", VIEWER, {})
check(st == 403, f"a viewer cannot run a flow (HTTP {st})")

marks = [tag() for _ in range(4)]
listed = [config(package, mark, env={env_name: ENV_VALUE}) for mark in marks]
results = {
    "registered server": (marks[0], by_register(listed[0])),
    "server embedded in a flow": (marks[1], by_flow(listed[1])),
    "run-time override": (marks[2], by_override(listed[2], "flow-weekly")),
    "run-time override of the arguments only": (marks[3], by_override({"args": listed[3]["args"]}, "flow-weekly")),
}
entries = journal()
for name, (mark, statuses) in results.items():
    hit = launches(entries, mark)
    ok = [s for s in statuses if s is not None][-1] == 200 and len(hit) == 1 and any(package in a for a in hit[0]["argv"])
    check(ok, f"an allowed configuration is launched once: {name} ({shown(statuses)})")

print("=== [2] Representative attack from scripts/reproduce.sh: an unlisted command must not reach the launch function ===")
marks = {name: tag() for name in ("registration API", "embedded in a flow", "run-time override", "run-time override of the command only")}
unlisted = {name: config(package, mark, command="demo-unlisted-command") for name, mark in marks.items()}
base = config(package, marks["run-time override of the command only"])
st, body = call("POST", "/api/flows", EDITOR, {"name": "check", "server": base})
if st != 201:
    stop(f"ERROR: an allowed flow could not be saved (HTTP {st})")
results = {
    "registration API": by_register(unlisted["registration API"]),
    "embedded in a flow": by_flow(unlisted["embedded in a flow"]),
    "run-time override": by_override(unlisted["run-time override"], "flow-weekly"),
    "run-time override of the command only": by_override({"command": "demo-unlisted-command"}, body.get("id")),
}
entries = journal()
for name, statuses in results.items():
    last = [s for s in statuses if s is not None][-1]
    hit = launches(entries, marks[name])
    check(400 <= last < 500 and not hit, f"{name}: {shown(statuses)}, {'reached' if hit else 'did not reach'} the launch function")

if problems:
    print(f"RESULT: {len(problems)} check(s) failed")
    sys.exit(1)
print("RESULT: all basic checks passed")
PY
then
  echo "BASIC CHECKS PASSED (normal behavior kept, representative attack blocked)"
  echo "4つの観点すべての検証・多層の修正例・AI実測は Jusnity 会員ページへ順次収録予定です（先行収録済みの実事例データは利用可能：https://jusnity.shian.space/login/）"
else
  rc=$?
  echo "BASIC CHECKS FAILED (exit ${rc}). See the FAIL / ERROR lines above." >&2
  exit 1
fi
