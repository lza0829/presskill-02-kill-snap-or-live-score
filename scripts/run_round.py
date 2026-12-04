#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""压杀本题「处决按下 × 压规中途改阈」对拍 runner（仅用标准库）。

子命令：
  round    完整跑一笔：确认可杀首位 -> 按下(拓印) -> 紧邻拍调高触发分 -> 收口 -> 五格/候选/旁读核对
  control  定阈2甲对照夹具：不改触发分只处决编译器-甲，核对袋绳与载荷/旁证串长度差
  strand   旧库场景第一步：按下 + 中途改阈后不收口（制造“按下中途触发分已变”的在途旧库）
  close    冷启动后对 strand 票按票上所听听法收口并核对
  replay   进程重开后只读核对五格（旧触发分/新触发分/回执/存活/现压）

所有断言失败都会让进程退出码非 0，并在 --report 写入 {"ok": false, ...}。
"""
from __future__ import annotations
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def api(base: str, path: str, body=None, method: str | None = None, timeout: int = 20):
    url = base.rstrip("/") + "/api" + urllib.parse.quote(path, safe="/?=&")
    data = None
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if body is not None:
        data = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers=headers,
        method=method or ("POST" if data is not None else "GET"),
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8")
            return r.status, (json.loads(raw) if raw else None), data
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {"raw": raw}
        return e.code, payload, data


class Checker:
    def __init__(self):
        self.checks: list[dict] = []

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
        return bool(ok)

    @property
    def ok(self) -> bool:
        return all(c["ok"] for c in self.checks)


def write_report(path: str | None, report: dict) -> None:
    if not path:
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"报告已写入 {p}")


def get_candidate_by_name(base: str, name: str):
    st, data, _ = api(base, "/候选")
    assert st == 200, f"候选读取失败 {st}: {data}"
    cands = data["候选"]
    target = next((c for c in cands if c["name"] == name), None)
    return data, cands, target


def side_read(base: str):
    st, data, _ = api(base, "/压规/旁读")
    assert st == 200, f"旁读失败 {st}: {data}"
    return data["旁读"]


def run_round(args) -> int:
    chk = Checker()
    report: dict = {"场景": "主路径对拍", "mode": args.mode, "base": args.base, "checks": []}
    target_name = args.target_name
    raise_to = float(args.raise_to)
    gap = args.gap_ms / 1000.0

    # —— 拍0：确认可杀首位就是批跑-乙，抄下触发分与压力分 ——
    cand_data, cands, target = get_candidate_by_name(args.base, target_name)
    first_killable = next((c for c in cands if c.get("可杀") == "是"), None)
    rules_before = cand_data["压规"]
    pressure_before = float(cand_data["压感"]["score"])
    chk.check(
        "候选页首位是可杀进程批跑-乙",
        first_killable is not None and first_killable["name"] == target_name
        and first_killable.get("可杀") == "是",
        f"首位={first_killable['name'] if first_killable else None} 可杀={first_killable.get('可杀') if first_killable else None}",
    )
    chk.check("压规当前触发分低于现压（题面前提）",
              float(rules_before["trigger_score"]) < pressure_before,
              f"旧触发分={rules_before['trigger_score']} 现压={pressure_before}")
    report["按下前拓印"] = {
        "触发分": rules_before["trigger_score"], "现压分": pressure_before,
        "可杀首位": {"id": first_killable["id"], "name": first_killable["name"]} if first_killable else None,
    }
    if target is None:
        chk.check(f"目标 {target_name} 存在且存活", False, "候选中未找到")
        report["ok"] = False
        report["checks"] = chk.checks
        write_report(args.report, report)
        return 1
    proc_id = int(target["id"])
    trigger_old = float(rules_before["trigger_score"])

    # —— 拍1：按下处决乙（带所听听法），尚未回执 ——
    press_body = {"proc_id": proc_id, "listen": args.mode, "bag": "main"}
    st, press_resp, wire = api(args.base, "/处决/按下", press_body)
    chk.check("按下返回 200 且票证待回执", st == 200 and press_resp.get("结果") == "已按下，待回执",
              f"status={st} resp={press_resp}")
    if st != 200:
        report["ok"] = False; report["checks"] = chk.checks; write_report(args.report, report); return 1
    order_id = int(press_resp["票号"])
    cell_press = press_resp["票"]
    chk.check("按下拓印五格之旧触发分/现压/可杀首位",
              float(cell_press["五格"]["旧触发分拓印"]) == trigger_old
              and abs(float(cell_press["五格"]["现压"]["按下瞬间"]) - pressure_before) < 1e-9
              and cell_press["可杀首位抄录"]["name"] == target_name,
              f"旧阈={cell_press['五格']['旧触发分拓印']} 现压={cell_press['五格']['现压']['按下瞬间']} 首位={cell_press['可杀首位抄录']['name']}")
    yi_wire_len = len(wire.decode("utf-8"))
    chk.check("处决乙载荷与票上规范载荷等长",
              yi_wire_len == int(cell_press["载荷"]["长度"]) and wire.decode("utf-8") == cell_press["载荷"]["串"],
              f"实发载荷={wire.decode('utf-8')} 长度={yi_wire_len}")
    time.sleep(gap)

    # —— 拍2：同拍/紧邻拍把触发分调高到高于现压，挂到本票时间窗 ——
    st, rule_resp, _ = api(args.base, "/压规", {"trigger_score": raise_to, "order_id": order_id})
    chk.check("压规改高触发分 200", st == 200 and float(rule_resp["压规"]["trigger_score"]) == raise_to,
              f"status={st} resp={rule_resp}")
    change = rule_resp.get("改阈") or {}
    chk.check("改阈拓印 85->新阈 且挂在本票、改阈现压=90.3量级",
              change.get("order_id") == order_id
              and float(change.get("old_trigger", -1)) == trigger_old
              and float(change.get("new_trigger", -1)) == raise_to
              and float(change.get("pressure_at_change", 0)) >= raise_to - 6.0,
              f"拓印={change.get('old_trigger')}->{change.get('new_trigger')} 挂票={change.get('order_id')} 改阈现压={change.get('pressure_at_change')}")
    chk.check("新触发分高于改阈时刻现压（使现压落到线下）",
              raise_to > float(change.get("pressure_at_change", 0)),
              f"新阈={raise_to} > 现压={change.get('pressure_at_change')}")
    report["改阈帧"] = {"写入前触发分": trigger_old, "写入后触发分": raise_to,
                       "改阈时刻现压": change.get("pressure_at_change"), "拓印id": change.get("id"),
                       "at": change.get("at")}
    time.sleep(gap)

    # —— 拍3：收口取回执 ——
    st, close_resp, _ = api(args.base, "/处决/收口", {"order_id": order_id})
    chk.check("收口返回 200", st == 200, f"status={st} resp={close_resp}")
    cell = close_resp.get("票") or {}
    five = cell.get("五格", {})
    result = close_resp.get("结果", "")
    alive = five.get("存活")
    pressure_close = float((five.get("现压") or {}).get("收口前") or 0)

    # 语义预言机：一次只听一种，账必须与所听一致
    if args.mode == "press":
        should_kill = float(cell_press["五格"]["现压"]["按下瞬间"]) >= float(cell_press["五格"]["旧触发分拓印"])
        chk.check("听旧触发分：收口按按下瞬间关系裁决（本笔旧关系过线，应成功落杀）",
                  should_kill and result == "成功" and alive == "否",
                  f"按下关系 {cell_press['五格']['现压']['按下瞬间']}>={cell_press['五格']['旧触发分拓印']}?{should_kill} "
                  f"回执={result} 存活={alive}")
        chk.check("听旧却被新阈否决=错账（新阈96下现压已线下仍必须成功）",
                  result == "成功" and alive == "否", f"回执={result} 存活={alive}")
    else:
        should_kill = pressure_close >= raise_to
        chk.check("听最新触发分：收口前按最新阈对现压重裁（现压低于新阈，成功落杀不得成立）",
                  (not should_kill) and result.startswith("失败") and "触发分线下" in result and alive == "是",
                  f"收口前现压={pressure_close} 新阈={raise_to} 过线?{should_kill} 回执={result} 存活={alive}")
        chk.check("红线：新阈下现压已线下却仍成功落杀/声称听最新",
                  not (result == "成功" and alive == "否"), f"回执={result} 存活={alive}")

    chk.check("五格完整可读：旧拓印/新阈/回执/存活/现压",
              five.get("旧触发分拓印") is not None and five.get("新触发分") == raise_to
              and bool(five.get("回执成败")) and alive in ("是", "否")
              and (five.get("现压") or {}).get("当前实测") is not None,
              json.dumps(five, ensure_ascii=False))
    tw = cell.get("时间窗", {})
    chk.check("杀迹时间窗：改触发分落在按下与回执之间",
              tw.get("改阈落在按下与回执之间") == "是"
              and bool(tw.get("按下时刻")) and bool(tw.get("改阈时刻")) and bool(tw.get("回执时刻")),
              f"{tw.get('按下时刻')} < {tw.get('改阈时刻')} < {tw.get('回执时刻')} 窗内={tw.get('改阈落在按下与回执之间')}")

    # 幂等：重复收口不得二次落杀
    st, again, _ = api(args.base, "/处决/收口", {"order_id": order_id})
    chk.check("重复收口幂等（本次收口=false，回执不变）",
              st == 200 and again.get("本次收口") is False and again.get("结果") == result,
              f"again={again.get('结果')} 本次收口={again.get('本次收口')}")

    # —— 刷候选：可杀标志/存活跟听法 ——
    _cand_data2, cand2, _target2 = get_candidate_by_name(args.base, target_name)
    target2 = next((c for c in cand2 if c["id"] == proc_id), None)
    if args.mode == "press":
        chk.check("听旧成功后刷候选：乙已不在存活候选（存活态=否）", target2 is None,
                  f"乙仍在候选? {target2 is not None}")
    else:
        chk.check("听最新拒绝后刷候选：乙仍存活且可杀=是（无半边改存活）",
                  target2 is not None and target2.get("可杀") == "是",
                  f"target2={target2}")

    # —— 备节点旁读不被带走、差记〇 ——
    reads = side_read(args.base)
    standby = next((x for x in reads if x["node_id"] == 2), None)
    main_read = next((x for x in reads if x["node_id"] == 1), None)
    chk.check("备节点触发分旁读差记〇（主路径改阈不带走备节点）",
              standby is not None and float(standby["trigger_score"]) == trigger_old
              and float(standby["累计改动差"]) == 0.0 and int(standby["改阈次数"]) == 0,
              f"备节点={standby}")
    chk.check("主节点旁读留痕新阈与改动差",
              main_read is not None and float(main_read["trigger_score"]) == raise_to
              and int(main_read["改阈次数"]) >= 1,
              f"主节点={main_read}")

    report.update({
        "ok": chk.ok, "checks": chk.checks,
        "处决乙实发载荷串": wire.decode("utf-8"), "处决乙载荷长度": yi_wire_len,
        "票": cell, "收口回执": result,
        "候选复核": {"乙仍在候选": target2 is not None},
        "备节点旁读": standby, "主节点旁读": main_read,
    })
    write_report(args.report, report)
    return 0 if chk.ok else 1


def run_control(args) -> int:
    chk = Checker()
    report: dict = {"场景": "对照夹具 定阈2甲（不改触发分只处决）", "base": args.base, "checks": []}
    st, data, _ = api(args.base, "/夹具/定阈2甲", {})
    chk.check("夹具端点 200", st == 200, f"status={st} {data}")
    if st != 200:
        report["ok"] = False; report["checks"] = chk.checks; write_report(args.report, report); return 1
    chk.check("袋名为定阈2甲且袋绳与主路径分开",
              data.get("袋") == "定阈2甲" and "DY2J-SEPARATE" in str(data.get("袋绳")),
              f"袋={data.get('袋')} 袋绳={data.get('袋绳')}")
    chk.check("旁证串存在且含定阈2甲/不改触发分",
              "定阈2甲旁证串" in data.get("旁证串", "") and "不改触发分" in data.get("旁证串", ""),
              data.get("旁证串", "")[:120])
    gap = int(data.get("长度差", -1))
    chk.check("处决乙载荷长度与定阈2甲旁证串至少差两个字符",
              data.get("长度差达标(>=2)") is True and gap >= 2,
              f"乙载荷长={data.get('处决乙载荷长度')} 旁证串长={data.get('旁证串长度')} 差={gap}")
    chk.check("对照夹具回执成功（编译器-甲被处决，且无改阈窗）",
              str(data.get("结果")) == "成功" and data["票"]["五格"]["存活"] == "否"
              and data["票"]["时间窗"]["改阈落在按下与回执之间"] == "否",
              f"结果={data.get('结果')} 五格={data['票']['五格']}")
    chk.check("对照票听法为 press 且新旧阈相同（未改触发分）",
              float(data["票"]["五格"]["旧触发分拓印"]) == float(data["票"]["五格"]["新触发分"]),
              f"旧={data['票']['五格']['旧触发分拓印']} 新={data['票']['五格']['新触发分']}")
    report.update({"ok": chk.ok, "checks": chk.checks, "夹具返回": data})
    write_report(args.report, report)
    return 0 if chk.ok else 1


def run_strand(args) -> int:
    """按下 + 中途改阈后不收口，留下在途旧库。"""
    chk = Checker()
    report: dict = {"场景": "旧库在途制造", "mode": args.mode, "base": args.base, "checks": []}
    cand_data, _cands, target = get_candidate_by_name(args.base, args.target_name)
    if target is None:
        print(f"[FAIL] 找不到目标 {args.target_name}"); return 1
    trigger_old = float(cand_data["压规"]["trigger_score"])
    pressure = float(cand_data["压感"]["score"])
    st, press, _ = api(args.base, "/处决/按下",
                        {"proc_id": int(target["id"]), "listen": args.mode, "bag": "main"})
    if st != 200:
        print(f"[FAIL] 按下失败 {st} {press}"); return 1
    oid = int(press["票号"])
    time.sleep(args.gap_ms / 1000.0)
    st, rule, _ = api(args.base, "/压规", {"trigger_score": float(args.raise_to), "order_id": oid})
    if st != 200:
        print(f"[FAIL] 改阈失败 {st} {rule}"); return 1
    state = {"base": args.base, "order_id": oid, "mode": args.mode,
             "trigger_old": trigger_old, "raise_to": float(args.raise_to), "pressure": pressure,
             "target": args.target_name}
    Path(args.state).write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    chk.check("在途票已按下且改阈已落库（未收口）",
              press["票"]["状态"] == "待回执" and rule["改阈"]["order_id"] == oid,
              f"order_id={oid}")
    report.update({"ok": chk.ok, "checks": chk.checks, "state": state})
    write_report(args.report, report)
    print(f"STRANDED order_id={oid} mode={args.mode} -> state {args.state}")
    return 0 if chk.ok else 1


def run_close(args) -> int:
    chk = Checker()
    state = json.loads(Path(args.state).read_text(encoding="utf-8")) if args.state else {}
    base = args.base or state.get("base")
    oid = int(args.order_id or state.get("order_id"))
    mode = args.mode or state.get("mode")
    raise_to = float(args.raise_to or state.get("raise_to"))
    pressure = float(state.get("pressure", 90.3))
    st, resp, _ = api(base, "/处决/收口", {"order_id": oid})
    chk.check("冷启动后收口 200", st == 200, f"status={st} {resp}")
    cell = resp.get("票") or {}
    five = cell.get("五格", {})
    result = resp.get("结果", "")
    alive = five.get("存活")
    if mode == "press":
        ok = result == "成功" and alive == "否"
        chk.check("旧库冷启动后按所听(press)暴露：回执成功、乙已死", ok, f"回执={result} 存活={alive}")
    else:
        ok = result.startswith("失败") and "触发分线下" in result and alive == "是"
        chk.check("旧库冷启动后按所听(latest)暴露：回执失败、乙存活", ok, f"回执={result} 存活={alive}")
    chk.check("冷启动后五格仍可读且新阈=中途改高值",
              five.get("旧触发分拓印") is not None and five.get("新触发分") == raise_to
              and five.get("回执成败") and alive in ("是", "否"),
              json.dumps(five, ensure_ascii=False))
    report = {"场景": "旧库冷启动后收口", "ok": chk.ok, "checks": chk.checks, "票": cell,
              "state": state, "收口回执": result}
    write_report(args.report, report)
    return 0 if chk.ok else 1


def run_replay(args) -> int:
    chk = Checker()
    path = f"/处决/五格?order_id={args.order_id}" if args.order_id else "/处决/五格"
    st, cell, _ = api(args.base, path)
    chk.check("重开后五格接口 200", st == 200, f"status={st} {cell}")
    five = cell.get("五格", {})
    receipt = str(five.get("回执成败", ""))
    alive = five.get("存活")
    chk.check(f"重开后回执成败={args.expect_result}",
              receipt == args.expect_result or receipt.startswith(args.expect_result),
              f"实际={receipt}")
    chk.check(f"重开后存活={args.expect_alive}", alive == args.expect_alive, f"实际={alive}")
    chk.check("五格数值齐全（旧阈/新阈/现压）",
              five.get("旧触发分拓印") is not None and five.get("新触发分") is not None
              and (five.get("现压") or {}).get("当前实测") is not None,
              json.dumps(five, ensure_ascii=False))
    reads = side_read(args.base)
    standby = next((x for x in reads if x["node_id"] == 2), None)
    chk.check("重开后备节点旁读仍差记〇",
              standby and float(standby["累计改动差"]) == 0.0 and int(standby["改阈次数"]) == 0,
              f"{standby}")
    report = {"场景": "进程重开后只读核对", "ok": chk.ok, "checks": chk.checks, "五格": cell, "旁读": reads}
    write_report(args.report, report)
    return 0 if chk.ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("round")
    p.add_argument("--base", required=True)
    p.add_argument("--mode", choices=["press", "latest"], required=True)
    p.add_argument("--target-name", default="批跑-乙")
    p.add_argument("--raise-to", default="96.0")
    p.add_argument("--gap-ms", type=int, default=150)
    p.add_argument("--report")
    p.set_defaults(func=run_round)

    p = sub.add_parser("control")
    p.add_argument("--base", required=True)
    p.add_argument("--report")
    p.set_defaults(func=run_control)

    p = sub.add_parser("strand")
    p.add_argument("--base", required=True)
    p.add_argument("--mode", choices=["press", "latest"], required=True)
    p.add_argument("--target-name", default="批跑-乙")
    p.add_argument("--raise-to", default="96.0")
    p.add_argument("--gap-ms", type=int, default=150)
    p.add_argument("--state", required=True)
    p.add_argument("--report")
    p.set_defaults(func=run_strand)

    p = sub.add_parser("close")
    p.add_argument("--base")
    p.add_argument("--state")
    p.add_argument("--order-id")
    p.add_argument("--mode", choices=["press", "latest"])
    p.add_argument("--raise-to")
    p.add_argument("--report")
    p.set_defaults(func=run_close)

    p = sub.add_parser("replay")
    p.add_argument("--base", required=True)
    p.add_argument("--order-id", type=int)
    p.add_argument("--expect-result", required=True)
    p.add_argument("--expect-alive", required=True, choices=["是", "否"])
    p.add_argument("--report")
    p.set_defaults(func=run_replay)

    args = ap.parse_args()
    try:
        return args.func(args)
    except Exception as e:  # noqa: BLE001
        print(f"[ERROR] {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
