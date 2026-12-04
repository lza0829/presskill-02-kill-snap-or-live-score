from __future__ import annotations
import json
import time
from typing import Any

from app.config import LISTEN_MODE, LISTEN_LABEL
from app.services.common import now, row_dict
from app.services import oom as om

LISTEN_MODES = ("press", "latest")

# 对照夹具：无改触发分、只处决「编译器-甲」，与主路径「批跑-乙」分袋。
CONTROL_BAG = "定阈2甲"
CONTROL_ROPE = "presskill/另袋/定阈2甲/绳=DY2J-SEPARATE"
CONTROL_EVIDENCE_PREFIX = "定阈2甲旁证串"


def ms_now() -> int:
    return int(time.time() * 1000)


def resolve_listen(explicit: str | None, node_rules: dict | None = None) -> str:
    mode = (explicit or "").strip().lower()
    if mode in LISTEN_MODES:
        return mode
    node_mode = str((node_rules or {}).get("listen_mode") or "").strip().lower()
    if node_mode in LISTEN_MODES:
        return node_mode
    return LISTEN_MODE if LISTEN_MODE in LISTEN_MODES else "press"


def canonical_payload(proc_id: int, listen: str, bag: str) -> str:
    """按下请求的规范化载荷串——长度核对以它为准（与前端 JSON.stringify 同序）。"""
    return json.dumps(
        {"proc_id": int(proc_id), "listen": listen, "bag": bag},
        separators=(",", ":"),
        ensure_ascii=False,
    )


def fmt_num(v: Any) -> str:
    if v is None:
        return "-"
    try:
        return f"{float(v):g}"
    except (TypeError, ValueError):
        return str(v)


def get_order(conn, order_id: int) -> dict:
    row = conn.execute("SELECT * FROM kill_orders WHERE id=?", (order_id,)).fetchone()
    if not row:
        raise KeyError(f"处决票不存在: {order_id}")
    return row_dict(row)


def list_orders(conn, *, bag: str | None = None, node_id: int | None = None, limit: int = 50) -> list[dict]:
    sql = "SELECT * FROM kill_orders WHERE 1=1"
    args: list[Any] = []
    if bag:
        sql += " AND bag=?"
        args.append(bag)
    if node_id is not None:
        sql += " AND node_id=?"
        args.append(node_id)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(int(limit))
    return [row_dict(r) for r in conn.execute(sql, args).fetchall()]


def pending_orders(conn, node_id: int | None = None) -> list[dict]:
    sql = "SELECT * FROM kill_orders WHERE state='待回执'"
    args: list[Any] = []
    if node_id is not None:
        sql += " AND node_id=?"
        args.append(node_id)
    sql += " ORDER BY id DESC"
    return [row_dict(r) for r in conn.execute(sql, args).fetchall()]


def create_press(
    conn,
    *,
    node_id: int,
    proc_id: int,
    listen: str | None = None,
    bag: str = "main",
    fixture: str | None = None,
    evidence_str: str | None = None,
) -> dict:
    """按下处决：在同一事务内抄下旧触发分、现压分与可杀首位，开出待回执票。

    这一步只拓印、不落杀——真正的成败在 close_order 按票上所听模式裁决。
    """
    rules = om.get_rules(conn, node_id)
    listen = resolve_listen(listen, rules)
    p = om.get_pressure(conn, node_id)
    proc = conn.execute(
        "SELECT * FROM procs WHERE id=? AND node_id=?", (proc_id, node_id)
    ).fetchone()
    if not proc:
        raise KeyError("进程不存在")

    first = om.first_killable(conn, node_id)
    payload = canonical_payload(proc_id, listen, bag)
    ts = now()
    mts = ms_now()
    cur = conn.execute(
        """
        INSERT INTO kill_orders(
          node_id, bag, fixture, proc_id, proc_name, listen, state,
          trigger_old, pressure_press, first_cand_id, first_cand_name, first_cand_flag,
          payload, payload_len, pressed_at, pressed_ms,
          evidence_str, evidence_len
        ) VALUES (?,?,?,?,?,?,'待回执',?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            node_id, bag, fixture, int(proc_id), proc["name"], listen,
            float(rules.get("trigger_score") or 0),
            float(p.get("score") or 0),
            first["id"] if first else None,
            first["name"] if first else None,
            first.get("可杀") if first else None,
            payload, len(payload.encode("utf-8")), ts, mts,
            evidence_str, len(evidence_str.encode("utf-8")) if evidence_str else None,
        ),
    )
    order_id = int(cur.lastrowid)
    om.add_event(
        conn, node_id, "处决按下",
        f"票#{order_id}|{proc['name']}({proc_id})|{LISTEN_LABEL[listen]}|"
        f"旧触发分拓印{rules.get('trigger_score')}|按下现压{p.get('score')}|"
        f"可杀首位{first['name'] if first else '-'}",
    )
    return get_order(conn, order_id)


def record_rule_change(
    conn,
    *,
    node_id: int,
    old_trigger: float,
    new_trigger: float,
    order_id: int | None = None,
    kind: str = "改压规",
) -> dict:
    """压规改阈留痕：旧/新/差/改阈时刻现压，并尽力挂到同窗的待回执票上。"""
    p = om.get_pressure(conn, node_id)
    ts = now()
    mts = ms_now()
    delta = round(float(new_trigger) - float(old_trigger), 2)
    cur = conn.execute(
        """
        INSERT INTO rule_changes(node_id, old_trigger, new_trigger, delta,
                                 pressure_at_change, order_id, kind, at, at_ms)
        VALUES (?,?,?,?,?,?,?,?,?)
        """,
        (node_id, float(old_trigger), float(new_trigger), delta,
         float(p.get("score") or 0), order_id, kind, ts, mts),
    )
    change_id = int(cur.lastrowid)

    linked = None
    if order_id:
        o = conn.execute(
            "SELECT * FROM kill_orders WHERE id=? AND node_id=?", (order_id, node_id)
        ).fetchone()
        if o and o["state"] == "待回执":
            linked = dict(o)
    if linked is None:
        o = conn.execute(
            "SELECT * FROM kill_orders WHERE node_id=? AND state='待回执' "
            "AND rule_change_id IS NULL ORDER BY id DESC LIMIT 1",
            (node_id,),
        ).fetchone()
        if o:
            linked = dict(o)

    if linked is not None:
        conn.execute(
            "UPDATE kill_orders SET rule_change_id=?, trigger_new=?, "
            "pressure_change=?, changed_at=?, changed_ms=? WHERE id=?",
            (change_id, float(new_trigger), float(p.get("score") or 0), ts, mts, linked["id"]),
        )
        conn.execute("UPDATE rule_changes SET order_id=? WHERE id=?", (linked["id"], change_id))
    om.add_event(
        conn, node_id, kind,
        f"触发分 {old_trigger}->{new_trigger}（差{delta:+g}）|改阈现压{p.get('score')}|"
        f"时刻{ts}|挂票#{linked['id'] if linked else '-'}",
    )
    return row_dict(conn.execute("SELECT * FROM rule_changes WHERE id=?", (change_id,)).fetchone())


def hard_gate_reason(conn, node_id: int, proc) -> str | None:
    """与既有 /处决 完全一致的硬门槛（冻结/仅限流/已死/受护）。

    护名、限流只是旁证门槛，绝不替代触发分中途重裁。
    """
    rules = om.get_rules(conn, node_id)
    th = om.get_throttle(conn, node_id)
    if rules.get("frozen") == "是":
        return "失败:压规已冻结"
    if rules.get("allow_kill") != "是" or rules.get("throttle_only") == "是":
        return "失败:仅限流禁处决"
    if th.get("mode") == "开启" and rules.get("throttle_only") == "是":
        return "失败:限流档禁处决"
    if proc["alive"] != "是":
        return "失败:已死"
    if int(proc["id"]) in om.protected_ids(conn, node_id):
        return "失败:受护"
    return None


def _link_window_change(conn, o: dict, closed_ms: int) -> int | None:
    """若票上没挂改阈，但按下~回执时间窗内确有改阈，补挂并返回 change_id。"""
    if o.get("rule_change_id"):
        return int(o["rule_change_id"])
    rc = conn.execute(
        "SELECT * FROM rule_changes WHERE node_id=? AND at_ms BETWEEN ? AND ? "
        "ORDER BY id DESC LIMIT 1",
        (o["node_id"], int(o["pressed_ms"]), closed_ms),
    ).fetchone()
    if not rc:
        return None
    conn.execute(
        "UPDATE kill_orders SET rule_change_id=?, trigger_new=?, pressure_change=?, "
        "changed_at=?, changed_ms=? WHERE id=?",
        (rc["id"], rc["new_trigger"], rc["pressure_at_change"], rc["at"], rc["at_ms"], o["id"]),
    )
    conn.execute("UPDATE rule_changes SET order_id=? WHERE id=? AND order_id IS NULL", (o["id"], rc["id"]))
    return int(rc["id"])


def close_order(conn, order_id: int) -> tuple[dict, bool]:
    """收口：按票上所听的那一种听法裁决，落杀/拒绝在同一事务内一次成型。

    返回 (票证, 本次是否真的完成收口)。重复收口幂等返回旧票，不二次落杀。
    """
    o = get_order(conn, order_id)
    if o["state"] != "待回执":
        return o, False

    nid = int(o["node_id"])
    listen = o["listen"] if o["listen"] in LISTEN_MODES else resolve_listen(None)
    rules_now = om.get_rules(conn, nid)
    p_now = om.get_pressure(conn, nid)
    score_now = float(p_now.get("score") or 0)
    proc = conn.execute(
        "SELECT * FROM procs WHERE id=? AND node_id=?", (o["proc_id"], nid)
    ).fetchone()
    if not proc:
        raise KeyError("进程不存在")

    closed_ts = now()
    closed_ms = ms_now()
    change_id = _link_window_change(conn, o, closed_ms)

    # —— 本题唯一的触发分重裁：一次只听一种 ——
    if listen == "press":
        th_use = float(o["trigger_old"] if o["trigger_old"] is not None else rules_now["trigger_score"])
        score_use = float(o["pressure_press"] if o["pressure_press"] is not None else score_now)
        basis = (
            f"听按下前旧触发分：按下瞬间拓印现压{fmt_num(score_use)} 对 旧阈{fmt_num(th_use)}，"
            f"{'现压过线，旧关系成立，新阈不得否决本笔' if round(score_use,2) >= round(th_use,2) else '按下瞬间即线下'}"
        )
    else:
        th_use = float(rules_now["trigger_score"])
        score_use = score_now
        basis = (
            f"听最新触发分：收口前现压{fmt_num(score_use)} 对 最新阈{fmt_num(th_use)}，"
            f"{'现压仍过线' if round(score_use,2) >= round(th_use,2) else '现压已落到新触发分线下，成功落杀不得成立'}"
        )
    over_line = round(score_use, 2) >= round(th_use, 2)
    verdict = "过线" if over_line else "线下"

    gate_reason = hard_gate_reason(conn, nid, proc)

    pressure_after: float | None = None
    kill_log_id: int | None = None
    if gate_reason is not None:
        result = gate_reason
        alive_after = proc["alive"]
        log_score = score_now
    elif not over_line:
        result = (
            f"失败:触发分线下（{LISTEN_LABEL[listen]}："
            f"现压{fmt_num(score_use)}<触发{fmt_num(th_use)}）"
        )
        alive_after = proc["alive"]  # 拒绝不改存活态
        log_score = score_now
    else:
        # 唯一允许落杀的分支：硬门槛通过且所听阈关系成立
        conn.execute("UPDATE procs SET alive='否' WHERE id=?", (o["proc_id"],))
        om.bump_pressure(conn, nid, -int(proc["rss_mb"]))
        p_after = om.get_pressure(conn, nid)
        pressure_after = float(p_after.get("score") or 0)
        result = "成功"
        alive_after = "否"
        log_score = pressure_after

    log_cur = conn.execute(
        "INSERT INTO kill_log(node_id, proc_id, proc_name, result, score_seen, at) "
        "VALUES (?,?,?,?,?,?)",
        (nid, o["proc_id"], o["proc_name"], result, float(log_score), closed_ts),
    )
    kill_log_id = int(log_cur.lastrowid)

    changed_ms = o["changed_ms"]
    if change_id is not None and changed_ms is None:
        rc = conn.execute("SELECT at_ms FROM rule_changes WHERE id=?", (change_id,)).fetchone()
        changed_ms = int(rc["at_ms"]) if rc else None
    if change_id is not None and changed_ms is not None:
        window_in = 1 if int(o["pressed_ms"]) <= int(changed_ms) <= closed_ms else 0
    else:
        window_in = 0

    trigger_new = o["trigger_new"]
    if trigger_new is None:
        trigger_new = float(rules_now["trigger_score"])
    pressure_change = o["pressure_change"]
    if pressure_change is None:
        pressure_change = score_now

    conn.execute(
        """
        UPDATE kill_orders SET
          state=?, receipt_result=?, kill_log_id=?, alive_after=?,
          trigger_new=?, pressure_change=?, pressure_close=?, pressure_after=?,
          threshold_verdict=?, threshold_basis=?, closed_at=?, closed_ms=?, window_in=?
        WHERE id=?
        """,
        (
            "成功" if result == "成功" else "失败",
            result, kill_log_id, alive_after,
            float(trigger_new), float(pressure_change), score_now, pressure_after,
            verdict, basis, closed_ts, closed_ms, window_in, o["id"],
        ),
    )
    om.add_event(
        conn, nid, "处决回执",
        f"票#{o['id']}|{o['proc_name']}|{result}|{verdict}|听法={listen}|"
        f"改阈在按下与回执之间={'是' if window_in else '否'}|回执时刻{closed_ts}",
    )
    om.refresh_verify(conn, nid)
    return get_order(conn, order_id), True


def five_cells(conn, o: dict) -> dict:
    """把票证整理成题面要求的「五格」可读结构（冷启动后原样可读）。"""
    nid = int(o["node_id"])
    p_now = om.get_pressure(conn, nid)
    return {
        "票号": o["id"],
        "袋": o.get("bag") or "main",
        "夹具": o.get("fixture"),
        "节点": nid,
        "目标": {"proc_id": o["proc_id"], "proc_name": o["proc_name"]},
        "听法": o["listen"],
        "听法说明": LISTEN_LABEL.get(o["listen"], o["listen"]),
        "五格": {
            "旧触发分拓印": o.get("trigger_old"),
            "新触发分": o.get("trigger_new"),
            "回执成败": o.get("receipt_result") or o.get("state"),
            "存活": o.get("alive_after"),
            "现压": {
                "按下瞬间": o.get("pressure_press"),
                "改阈时刻": o.get("pressure_change"),
                "收口前": o.get("pressure_close"),
                "收口后": o.get("pressure_after"),
                "当前实测": float(p_now.get("score") or 0),
            },
        },
        "可杀首位抄录": {
            "id": o.get("first_cand_id"),
            "name": o.get("first_cand_name"),
            "可杀": o.get("first_cand_flag"),
        },
        "时间窗": {
            "按下时刻": o.get("pressed_at"),
            "改阈时刻": o.get("changed_at"),
            "回执时刻": o.get("closed_at"),
            "改阈落在按下与回执之间": ("是" if o.get("window_in") == 1 else "否" if o.get("window_in") == 0 else None),
            "pressed_ms": o.get("pressed_ms"),
            "changed_ms": o.get("changed_ms"),
            "closed_ms": o.get("closed_ms"),
            "rule_change_id": o.get("rule_change_id"),
        },
        "裁决": {"阈判": o.get("threshold_verdict"), "依据": o.get("threshold_basis")},
        "载荷": {"串": o.get("payload"), "长度": o.get("payload_len")},
        "旁证": {"串": o.get("evidence_str"), "长度": o.get("evidence_len")},
        "状态": o.get("state"),
    }


def run_control_fixture(conn, *, node_id: int, proc_id: int | None = None,
                        yi_payload_len: int | None = None) -> dict:
    """定阈2甲对照夹具：不改触发分、只处决编译器-甲，挂独立袋绳与旁证串。"""
    if proc_id is None:
        row = conn.execute(
            "SELECT * FROM procs WHERE node_id=? AND name LIKE '编译器-甲%' ORDER BY id LIMIT 1",
            (node_id,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM procs WHERE id=? AND node_id=?", (proc_id, node_id)
        ).fetchone()
    if not row:
        raise KeyError("对照夹具目标 编译器-甲 不存在")
    target = dict(row)

    ts = now()
    evidence = (
        f"{CONTROL_EVIDENCE_PREFIX}|袋={CONTROL_BAG}|袋绳={CONTROL_ROPE}|"
        f"节点{node_id}|目标={target['name']}(id={target['id']})|"
        f"不改触发分只处决|基线阈{om.get_rules(conn, node_id).get('trigger_score')}|"
        f"旁证时刻{ts}"
    )
    order = create_press(
        conn, node_id=node_id, proc_id=int(target["id"]), listen="press",
        bag=CONTROL_BAG, fixture=CONTROL_BAG, evidence_str=evidence,
    )
    closed, _ = close_order(conn, int(order["id"]))

    yi = conn.execute(
        "SELECT payload, payload_len FROM kill_orders "
        "WHERE bag='main' AND proc_name LIKE '%批跑-乙%' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if yi is not None:
        yi_payload = yi["payload"]
        yi_len = int(yi["payload_len"] or len(yi_payload.encode("utf-8")))
    else:
        yi_proc = conn.execute(
            "SELECT id FROM procs WHERE node_id=? AND name LIKE '%批跑-乙%' ORDER BY id LIMIT 1",
            (node_id,),
        ).fetchone()
        yi_id = int(yi_proc["id"]) if yi_proc else 5
        yi_payload = canonical_payload(yi_id, "press", "main")
        yi_len = len(yi_payload.encode("utf-8"))
    if yi_payload_len is not None:
        yi_len = int(yi_payload_len)

    ev_len = len(evidence.encode("utf-8"))
    return {
        "结果": closed.get("receipt_result") or closed.get("state"),
        "袋": CONTROL_BAG,
        "袋绳": CONTROL_ROPE,
        "袋路径约定": "PRESSKILL_DB 指向独立 db 文件即另袋；本记录在同库内以 bag=定阈2甲 分袋",
        "旁证串": evidence,
        "旁证串长度": ev_len,
        "处决乙载荷串": yi_payload,
        "处决乙载荷长度": yi_len,
        "长度差": abs(ev_len - yi_len),
        "长度差达标(>=2)": abs(ev_len - yi_len) >= 2,
        "票": five_cells(conn, closed),
    }
