#!/usr/bin/env bash
# 防御の欠如の確認：初期状態の構成で、4つの観点の欠如が実際に起きることを確かめる（127.0.0.1 の演習環境専用）。
# 起動関数は記録用の代役に置き換えてあり、コマンドは一切実行しない。見るのは「設定が起動関数まで届いたか」だけ。
# 終了コード：0＝4つとも確認できた、1＝欠如が起きなかった、2＝環境の問題で判定できない
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=scripts python3 - <<'PY'
import sys
from labkit import *

wait_ready()


def expect(layer, ok, seen):
    if not ok:
        print(f"NOT REPRODUCED {layer}: {seen}", file=sys.stderr)
        sys.exit(1)
    print(f"  REPRODUCED {layer}: {seen}")


st, catalog = call("GET", "/api/catalog", EDITOR)
if st != 200 or not catalog.get("packages"):
    stop(f"ERROR: could not read the catalog as the editor (HTTP {st})")
package = catalog["packages"][0]

print("=== [1] Layer 1: only the registration API checks the command ===")
unlisted = "demo-unlisted-command"
marks = {name: tag() for name in ("registration", "embedded", "override")}
results = {
    "registration": by_register(config(package, marks["registration"], command=unlisted)),
    "embedded": by_flow(config(package, marks["embedded"], command=unlisted)),
    "override": by_override(config(package, marks["override"], command=unlisted), "flow-weekly"),
}
entries = journal()
if results["registration"][0] != 422 or launches(entries, marks["registration"]):
    stop(f"ERROR: the registration API should refuse the unlisted command (expected HTTP 422, got {results['registration']})")
print(f"  registration API: {shown(results['registration'])}, not launched (refused as expected)")
for name, label in (("embedded", "embedded in a flow"), ("override", "given as a run-time override")):
    hit = launches(entries, marks[name])
    expect("Layer 1", hit, f"unlisted command {label}: {shown(results[name])}, {'reached' if hit else 'did not reach'} the launch function")
before = len(entries)
st, _ = call("POST", "/api/servers/srv-old-report/connect", EDITOR, {})
new = [e for e in journal()[before:] if any("demo-unlisted-report" in a for a in e["argv"])]
expect("Layer 1", new, f"unlisted command in a configuration saved by an older version: HTTP {st}, {'reached' if new else 'did not reach'} the launch function")

print("=== [2] Layer 2: any package can be named for an allowed command ===")
mark = tag()
result = by_register(config("demo-unlisted-package@9.9.9", mark))
hit = launches(journal(), mark)
expect("Layer 2", hit, f"unlisted package through the registration API: {shown(result)}, {'reached' if hit else 'did not reach'} the launch function")

print("=== [3] Layer 3: arguments are joined into one shell line, and unlisted variables pass ===")
mark = tag()
label = "--label=weekly report"
result = by_register(config(package, mark, args=(label,)))
hit = launches(journal(), mark)
if not hit:
    stop(f"ERROR: a listed configuration was not launched ({shown(result)})")
expect("Layer 3", label not in hit[0]["argv"], f"argv[0] is {hit[0]['argv'][0]!r}, and one argument with a space is {'joined into the line' if label not in hit[0]['argv'] else 'kept as one element'}")
mark = tag()
result = by_register(config(package, mark, env={"DEMO_UNLISTED_NAME": ENV_VALUE}))
hit = [e for e in launches(journal(), mark) if "DEMO_UNLISTED_NAME" in e["env"]]
expect("Layer 3", hit, f"unlisted environment variable: {shown(result)}, {'reached' if hit else 'did not reach'} the launch function")

print("=== [4] Layer 4: a public deployment hands out an editor session without credentials ===")
mode = inside("studio", "import os; print(os.environ.get('DEPLOY_MODE', ''))")
if mode != "public":
    stop(f"ERROR: this check needs DEPLOY_MODE=public (got {mode!r}). Unset LAB_DEPLOY_MODE and start again.")
st, body = call("POST", "/api/session/auto", None, {})
session = body.get("session")
expect("Layer 4", st == 200 and session, f"auto login without credentials in public mode: HTTP {st}")
st, _ = call("GET", "/api/servers", session)
expect("Layer 4", st == 200, f"the issued session can read the saved servers: HTTP {st}")

print("ALL 4 GAPS REPRODUCED (initial configuration)")
PY
