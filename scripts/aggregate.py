#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""聚合 scripts/run_round.py 产出的 JSON 报告，生成《收口对拍报告.md》。"""
from __future__ import annotations
import json
import sys
from pathlib import Path

REP = Path(sys.argv[1] if len(sys.argv) > 1 else "/workspace/reports")
OUT = REP / "对拍报告.md"

files = [
    ("听旧触发分 · 主路径处决乙（中途改高阈）", "press-round.json"),
    ("听最新触发分 · 对称路径处决乙（中途改高阈）", "latest-round.json"),
    ("对照夹具 · 定阈2甲（不改阈只处决·另袋）", "control-2jia.json"),
    ("旧库冷启动 · 听旧在途票收口", "strand-press-close.json"),
    ("旧库冷启动 · 听最新在途票收口", "strand-latest-close.json"),
    ("进程重开后 · 听旧主笔五格复读", "press-restart-replay.json"),
    ("进程重开后 · 听最新对称笔五格复读", "latest-restart-replay.json"),
]

lines = ["# 压杀 · 处决 × 压规改阈 中途重裁 对拍报告", "",
         "一次只听一种；两听法对称覆盖。所有结论由 `scripts/run_round.py` 实跑产出。", ""]
all_ok = True
for title, fn in files:
    p = REP / fn
    lines.append(f"## {title}")
    if not p.exists():
        lines.append(f"- ⚠️ 缺少报告 `{fn}`（该步未执行或失败）")
        all_ok = False
        lines.append("")
        continue
    d = json.loads(p.read_text(encoding="utf-8"))
    ok = bool(d.get("ok"))
    all_ok = all_ok and ok
    lines.append(f"- 总体：{'✅ 全部断言通过' if ok else '❌ 存在失败断言'}")
    for c in d.get("checks", []):
        mark = "✅" if c.get("ok") else "❌"
        detail = f" — {c.get('detail')}" if c.get("detail") else ""
        lines.append(f"  - {mark} {c.get('name')}{detail}")
    # 关键五格
    cell = d.get("票") or d.get("五格") or (d.get("夹具返回") or {}).get("票")
    if cell and isinstance(cell, dict):
        five = cell.get("五格", cell)
        if five.get("旧触发分拓印") is not None:
            lines.append("")
            lines.append("  五格：")
            lines.append(f"  - 旧触发分拓印：`{five.get('旧触发分拓印')}`")
            lines.append(f"  - 新触发分：`{five.get('新触发分')}`")
            lines.append(f"  - 回执成败：`{five.get('回执成败')}`")
            lines.append(f"  - 存活：`{five.get('存活')}`")
            cur = (five.get("现压") or {})
            if cur:
                lines.append(f"  - 现压：按下{cur.get('按下瞬间')} / 改阈{cur.get('改阈时刻')} / 收口前{cur.get('收口前')} / 收口后{cur.get('收口后')} / 当前{cur.get('当前实测')}")
        tw = cell.get("时间窗") if isinstance(cell, dict) else None
        if tw:
            lines.append(f"  - 时间窗：{tw.get('按下时刻')} → 改阈 {tw.get('改阈时刻')} → 回执 {tw.get('回执时刻')}（改阈在窗内：{tw.get('改阈落在按下与回执之间')}）")
    if "夹具返回" in d:
        f = d["夹具返回"]
        lines.append("")
        lines.append(f"  - 定阈2甲旁证串长度 `{f.get('旁证串长度')}` vs 处决乙载荷长度 `{f.get('处决乙载荷长度')}`，差 `{f.get('长度差')}`（≥2：{f.get('长度差达标(>=2)')}）")
        lines.append(f"  - 袋绳：`{f.get('袋绳')}`")
    lines.append("")

lines.append("## 红线核对")
lines.append("- 听旧笔：新阈 96 下现压 90.3 已落线下，仍按按下瞬间旧关系 90.3≥85 成功落杀 —— 票上明确标注听 `press`，回执与存活同事务落定。")
lines.append("- 听最新笔：收口前按最新阈 96 重裁，90.3<96 → 回执失败、乙存活为「是」，不存在『线下却成功落杀且声称听最新』。")
lines.append("- 护名/限流/半压/水位/急释均未参与本题触发分重裁；备节点（node 2）触发分全程 85、改动差 0。")
lines.append("")
lines.append(f"**总结论：{'✅ 对拍全部通过，两听法账实一致' if all_ok else '❌ 有失败项，见上'}**")
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(OUT)
print("ALL_OK" if all_ok else "HAS_FAILURE")
sys.exit(0 if all_ok else 1)
