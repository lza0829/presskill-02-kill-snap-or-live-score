from __future__ import annotations
import sqlite3
from app.services.common import now, row_dict


def active_node_id(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT id FROM nodes WHERE active='是' ORDER BY id LIMIT 1").fetchone()
    if not row:
        raise RuntimeError("无活动节点")
    return int(row["id"])


def get_pressure(conn: sqlite3.Connection, node_id: int) -> dict:
    row = conn.execute("SELECT * FROM pressure WHERE node_id=?", (node_id,)).fetchone()
    return row_dict(row)


def _legacy_rules(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT * FROM rules WHERE id=1").fetchone()
    return row_dict(row) if row else {}


def ensure_node_rules(conn: sqlite3.Connection) -> None:
    """为每个节点补齐节点级压规。

    旧库只有全局 rules(id=1)：主节点(通常 id=1)继承旧行（含可能已被中途改过的
    触发分），其余节点按 85.0 的基线独立建档——备节点的触发分不被主路径带走。
    """
    legacy = _legacy_rules(conn)
    nodes = conn.execute("SELECT id FROM nodes ORDER BY id").fetchall()
    for n in nodes:
        nid = int(n["id"])
        exists = conn.execute("SELECT 1 FROM node_rules WHERE node_id=?", (nid,)).fetchone()
        if exists:
            continue
        if nid == 1 and legacy:
            conn.execute(
                "INSERT INTO node_rules(node_id, trigger_score, sort_key, allow_kill, "
                "throttle_only, frozen, listen_mode) VALUES (?,?,?,?,?,?, 'press')",
                (
                    nid,
                    float(legacy.get("trigger_score") or 85.0),
                    legacy.get("sort_key") or "oom_score",
                    legacy.get("allow_kill") or "是",
                    legacy.get("throttle_only") or "否",
                    legacy.get("frozen") or "否",
                ),
            )
        else:
            conn.execute(
                "INSERT INTO node_rules(node_id, trigger_score, sort_key, allow_kill, "
                "throttle_only, frozen, listen_mode) VALUES (?, 85.0, 'oom_score', '是', '否', '否', 'press')",
                (nid,),
            )


def get_rules(conn: sqlite3.Connection, node_id: int | None = None) -> dict:
    """取节点级压规；node_id 缺省时取活动节点。

    返回行额外带 listen_mode（本节点默认听法）。旧全局 rules 仅作迁移来源与镜像。
    """
    if node_id is None:
        node_id = active_node_id(conn)
    ensure_node_rules(conn)
    row = conn.execute("SELECT * FROM node_rules WHERE node_id=?", (node_id,)).fetchone()
    if not row:  # 极端情况下节点刚建
        ensure_node_rules(conn)
        row = conn.execute("SELECT * FROM node_rules WHERE node_id=?", (node_id,)).fetchone()
    return row_dict(row)


def mirror_legacy_rules(conn: sqlite3.Connection, node_id: int, rules: dict) -> None:
    """主节点压规改动同步回旧全局 rules 表，保持老端点/老库可读。"""
    if int(node_id) != 1:
        return
    conn.execute(
        "UPDATE rules SET trigger_score=?, sort_key=?, allow_kill=?, throttle_only=?, frozen=? WHERE id=1",
        (
            rules.get("trigger_score"),
            rules.get("sort_key"),
            rules.get("allow_kill"),
            rules.get("throttle_only"),
            rules.get("frozen"),
        ),
    )


def rule_side_read(conn: sqlite3.Connection) -> list[dict]:
    """各节点触发分旁读：当前阈 + 累计改动差 + 改动次数。

    备节点没有发生过本题改阈，累计差记 0（差记〇）。
    """
    ensure_node_rules(conn)
    out = []
    for n in conn.execute("SELECT id, name, active FROM nodes ORDER BY id").fetchall():
        nid = int(n["id"])
        r = get_rules(conn, nid)
        agg = conn.execute(
            "SELECT COALESCE(SUM(delta),0) AS net, COUNT(*) AS cnt, "
            "COALESCE(MAX(new_trigger), NULL) AS last_new FROM rule_changes WHERE node_id=?",
            (nid,),
        ).fetchone()
        out.append(
            {
                "node_id": nid,
                "节点": n["name"],
                "active": n["active"],
                "trigger_score": r.get("trigger_score"),
                "listen_mode": r.get("listen_mode"),
                "累计改动差": round(float(agg["net"] or 0), 2),
                "改阈次数": int(agg["cnt"] or 0),
                "末次新阈": agg["last_new"],
            }
        )
    return out


def get_watermarks(conn: sqlite3.Connection, node_id: int) -> dict:
    row = conn.execute("SELECT * FROM watermarks WHERE node_id=?", (node_id,)).fetchone()
    return row_dict(row)


def get_throttle(conn: sqlite3.Connection, node_id: int) -> dict:
    row = conn.execute("SELECT * FROM throttle WHERE node_id=?", (node_id,)).fetchone()
    return row_dict(row)


def add_event(conn: sqlite3.Connection, node_id: int, kind: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO events(node_id, kind, detail, at) VALUES (?,?,?,?)",
        (node_id, kind, detail, now()),
    )


def protected_ids(conn: sqlite3.Connection, node_id: int) -> set[int]:
    rows = conn.execute(
        "SELECT proc_id FROM protect WHERE node_id=? AND active='是'",
        (node_id,),
    ).fetchall()
    ids = {int(r["proc_id"]) for r in rows}
    for r in conn.execute(
        "SELECT id FROM procs WHERE node_id=? AND protected='是' AND alive='是'",
        (node_id,),
    ):
        ids.add(int(r["id"]))
    return ids


def list_candidates(conn: sqlite3.Connection, node_id: int) -> list[dict]:
    rules = get_rules(conn, node_id)
    sort_key = (rules or {}).get("sort_key") or "oom_score"
    rows = conn.execute(
        "SELECT * FROM procs WHERE node_id=? AND alive='是' ORDER BY id",
        (node_id,),
    ).fetchall()
    prot = protected_ids(conn, node_id)
    p = get_pressure(conn, node_id)
    score = float(p.get("score") or 0)
    th = float(rules.get("trigger_score") or 0)
    items = []
    for r in rows:
        d = row_dict(r)
        d["受护"] = "是" if int(d["id"]) in prot else "否"
        d["可杀"] = "否" if d["受护"] == "是" else "是"
        # 阈线旁证：按【当前最新触发分】相对当前现压标注，仅作候选页旁读，
        # 不替代票证上按所听模式作出的重裁。
        d["现压分"] = score
        d["当前触发分"] = th
        d["当前阈线"] = "过线" if round(score, 2) >= round(th, 2) else "线下"
        items.append(d)
    if sort_key == "rss_mb":
        items.sort(key=lambda x: (-int(x["rss_mb"]), int(x["id"])))
    elif sort_key == "started_at":
        items.sort(key=lambda x: (x["started_at"], -int(x["oom_score"])))
    else:
        items.sort(key=lambda x: (-int(x["oom_score"]), -int(x["rss_mb"]), int(x["id"])))
    items.sort(key=lambda x: (0 if x["可杀"] == "是" else 1,))
    return items


def first_killable(conn: sqlite3.Connection, node_id: int) -> dict | None:
    for it in list_candidates(conn, node_id):
        if it.get("可杀") == "是":
            return it
    return None


def refresh_verify(conn: sqlite3.Connection, node_id: int) -> None:
    p = get_pressure(conn, node_id)
    alive = conn.execute(
        "SELECT COUNT(*) AS c, COALESCE(SUM(rss_mb),0) AS s FROM procs WHERE node_id=? AND alive='是'",
        (node_id,),
    ).fetchone()
    dead = conn.execute(
        "SELECT COUNT(*) AS c FROM procs WHERE node_id=? AND alive='否'",
        (node_id,),
    ).fetchone()
    th = get_throttle(conn, node_id)
    projections = [
        ("压力册", f"占用{p.get('used_mb',0)}/{p.get('total_mb',0)} 分{p.get('score',0)}"),
        ("进程台账", f"存活{alive['c']} RSS合计{alive['s']} 已死{dead['c']}"),
        ("限流态", f"{th.get('mode','无')}|帽{th.get('cap_mb',0)}"),
    ]
    conn.execute("DELETE FROM verify_proj WHERE node_id=?", (node_id,))
    ts = now()
    for kind, proj in projections:
        conn.execute(
            "INSERT INTO verify_proj(node_id, kind, projection, at) VALUES (?,?,?,?)",
            (node_id, kind, proj, ts),
        )


def recompute_score(conn: sqlite3.Connection, node_id: int) -> float:
    p = get_pressure(conn, node_id)
    if not p or not p.get("total_mb"):
        return 0.0
    used = int(p["used_mb"])
    total = int(p["total_mb"])
    score = round(used / total * 100.0, 1)
    conn.execute(
        "UPDATE pressure SET score=?, at=? WHERE node_id=?",
        (score, now(), node_id),
    )
    return score


def bump_pressure(conn: sqlite3.Connection, node_id: int, delta_mb: int) -> dict:
    p = get_pressure(conn, node_id)
    used = max(0, min(int(p["total_mb"]), int(p["used_mb"]) + delta_mb))
    conn.execute(
        "UPDATE pressure SET used_mb=?, at=? WHERE node_id=?",
        (used, now(), node_id),
    )
    score = recompute_score(conn, node_id)
    out = get_pressure(conn, node_id)
    out["score"] = score
    return out
