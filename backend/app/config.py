from __future__ import annotations
import os
from pathlib import Path

PROJECT_NAME = "压杀"
DB_PATH = Path(os.environ.get("PRESSKILL_DB", str(Path(__file__).resolve().parents[2] / "data" / "presskill.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

# 本笔处决听谁：
#   press  = 听按下前旧触发分（按下瞬间拓印关系定成败，中途改高不得否决已起处决）
#   latest = 听最新触发分（收口前按最新阈对现压重裁，线下则成功落杀不得成立）
# 单笔票证也可用请求体 listen 覆盖；一次只听一种，票上落印，不做锁序混用。
LISTEN_MODE = os.environ.get("PRESSKILL_LISTEN_MODE", "press").strip().lower()
if LISTEN_MODE not in ("press", "latest"):
    LISTEN_MODE = "press"

LISTEN_LABEL = {
    "press": "听按下前旧触发分",
    "latest": "听最新触发分重裁",
}
