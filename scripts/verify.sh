#!/usr/bin/env bash
# 压杀本题端到端对拍驱动：
#   5 个独立临时库/端口 -> 两听法对称主笔 + 定阈2甲另袋对照 + 两笔旧库冷启动收口 + 重开复读
# 用法: bash scripts/verify.sh
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PY:-/tmp/pkvenv/bin/python}"
[ -x "$PY" ] || PY="$(command -v python3)"
WORK="${WORK:-/tmp/pk-verify}"
REP="$ROOT/reports"
rm -rf "$WORK"
mkdir -p "$WORK/bags" "$REP/server-logs"

PORTS=(12910 12911 12912 12913 12914)
NAMES=(press latest control strand-press strand-latest)
DBS=(main-press.db main-latest.db dingyu2jia.db strand-press.db strand-latest.db)

pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do
    [ -n "$pid" ] && kill "$pid" 2>/dev/null || true
  done
  sleep 1 2>/dev/null || true
  for pid in "${pids[@]:-}"; do
    [ -n "$pid" ] && kill -9 "$pid" 2>/dev/null || true
  done
}
trap cleanup EXIT

start_server() {
  local name="$1" port="$2" db="$3"
  (
    cd "$ROOT/backend"
    PRESSKILL_DB="$db" exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$port"
  ) >"$WORK/$name.log" 2>&1 &
  local pid=$!
  pids+=("$pid")
  echo "$pid" > "$WORK/$name.pid"
  echo "started $name pid=$pid port=$port db=$db"
}

wait_health() {
  local port="$1" name="$2"
  curl -s -o /dev/null --retry 40 --retry-connrefused --retry-delay 1 \
    "http://127.0.0.1:$port/api/%E5%81%A5%E5%BA%B7" && echo "health OK: $name (:$port)" \
    || { echo "health FAIL: $name —— 日志尾部:"; tail -20 "$WORK/$name.log"; return 1; }
}

stop_server() {
  local name="$1"
  local pid
  pid="$(cat "$WORK/$name.pid" 2>/dev/null || true)"
  [ -n "$pid" ] && kill "$pid" 2>/dev/null || true
  for _ in $(seq 1 20); do
    if ! kill -0 "$pid" 2>/dev/null; then break; fi
    "$PY" -c 'import time; time.sleep(0.25)'
  done
  kill -9 "$pid" 2>/dev/null || true
}

run() {
  local logname="$1"; shift
  echo "=== $logname: $* ==="
  "$PY" -u "$ROOT/scripts/run_round.py" "$@" 2>&1 | tee "$REP/$logname.log"
  return "${PIPESTATUS[0]}"
}

FAIL=0

for i in 0 1 2 3 4; do
  start_server "${NAMES[$i]}" "${PORTS[$i]}" "$WORK/bags/${DBS[$i]}"
done
for i in 0 1 2 3 4; do
  wait_health "${PORTS[$i]}" "${NAMES[$i]}" || FAIL=1
done

# 1) 听旧触发分 · 主路径处决乙（中途改高阈 -> 成功落杀）
run press-round round --base "http://127.0.0.1:12910" --mode press \
  --raise-to 96.0 --report "$REP/press-round.json" || FAIL=1

# 2) 听最新触发分 · 对称路径处决乙（中途改高阈 -> 线下拒绝、存活不变）
run latest-round round --base "http://127.0.0.1:12911" --mode latest \
  --raise-to 96.0 --report "$REP/latest-round.json" || FAIL=1

# 3) 定阈2甲对照夹具 · 独立袋/库 · 不改阈只处决编译器-甲
run control-2jia control --base "http://127.0.0.1:12912" \
  --report "$REP/control-2jia.json" || FAIL=1

# 4) 旧库在途：按下+改阈后不收口，随后冷启动按所听收口
run strand-press strand --base "http://127.0.0.1:12913" --mode press \
  --raise-to 96.0 --state "$WORK/strand-press.json" --report "$REP/strand-press-step.json" || FAIL=1
stop_server strand-press
start_server strand-press 12913 "$WORK/bags/strand-press.db"
wait_health 12913 strand-press || FAIL=1
run strand-press-close close --state "$WORK/strand-press.json" \
  --report "$REP/strand-press-close.json" || FAIL=1
run strand-press-replay replay --base "http://127.0.0.1:12913" \
  --expect-result 成功 --expect-alive 否 --report "$REP/strand-press-replay.json" || FAIL=1

run strand-latest strand --base "http://127.0.0.1:12914" --mode latest \
  --raise-to 96.0 --state "$WORK/strand-latest.json" --report "$REP/strand-latest-step.json" || FAIL=1
stop_server strand-latest
start_server strand-latest 12914 "$WORK/bags/strand-latest.db"
wait_health 12914 strand-latest || FAIL=1
run strand-latest-close close --state "$WORK/strand-latest.json" \
  --report "$REP/strand-latest-close.json" || FAIL=1
run strand-latest-replay replay --base "http://127.0.0.1:12914" \
  --expect-result 失败 --expect-alive 是 --report "$REP/strand-latest-replay.json" || FAIL=1

# 5) 主笔两库进程重开后五格仍可读
stop_server press
start_server press 12910 "$WORK/bags/main-press.db"
wait_health 12910 press-restart || FAIL=1
run press-restart-replay replay --base "http://127.0.0.1:12910" \
  --expect-result 成功 --expect-alive 否 --report "$REP/press-restart-replay.json" || FAIL=1

stop_server latest
start_server latest 12911 "$WORK/bags/main-latest.db"
wait_health 12911 latest-restart || FAIL=1
run latest-restart-replay replay --base "http://127.0.0.1:12911" \
  --expect-result 失败 --expect-alive 是 --report "$REP/latest-restart-replay.json" || FAIL=1

cp "$WORK"/*.log "$REP/server-logs/" 2>/dev/null || true
cp "$WORK"/*.json "$REP/" 2>/dev/null || true

echo "=== 聚合报告 ==="
"$PY" "$ROOT/scripts/aggregate.py" "$REP"
AGG_RC=$?
echo "RUNNER_FAILURE_FLAG=$FAIL AGG_RC=$AGG_RC"
[ "$FAIL" -eq 0 ] && [ "$AGG_RC" -eq 0 ]
