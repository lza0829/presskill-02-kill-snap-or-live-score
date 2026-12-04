import React from "react";

const fmt = (v) => (v === null || v === undefined || v === "" ? "-" : String(v));

function Cell({ testid, label, value, tone, wide }) {
  return (
    <div className={`five-cell${wide ? " wide" : ""}`}>
      <div className="five-label">{label}</div>
      <div className={`five-value ${tone || ""}`} data-testid={testid}>
        {value}
      </div>
    </div>
  );
}

/**
 * 题面「五格」只读面板：旧触发分拓印 / 新触发分 / 回执成败 / 存活 / 现压。
 * 数据全部来自后端 settle.five_cells，冷启动后原样可读。
 * prefix 用于 data-testid，处决主页传 "cell"，笔证页传 `ev-<票号>`。
 */
export default function FiveCells({ cell, prefix = "cell" }) {
  if (!cell) return null;
  const five = cell.五格 || {};
  const cur = five.现压 || {};
  const tw = cell.时间窗 || {};
  const verdict = cell.裁决 || {};
  const payload = cell.载荷 || {};
  const evidence = cell.旁证 || {};
  const first = cell.可杀首位抄录 || {};
  const receipt = five.回执成败 ?? cell.状态 ?? "-";
  const alive = five.存活 ?? "-";
  const receiptTone = String(receipt).startsWith("成功") ? "ok" : String(receipt).startsWith("失败") ? "bad" : "warn";
  const aliveTone = alive === "否" ? "bad" : alive === "是" ? "ok" : "warn";

  return (
    <div className="five">
      <div className="five-head">
        <span className="five-title">
          票证 #{fmt(cell.票号)}
          <span className="tag">{fmt(cell.袋)}</span>
          {cell.夹具 ? <span className="tag tag-fixture">{fmt(cell.夹具)}</span> : null}
          <span className="tag tag-mode" data-testid={`${prefix}-listen`}>
            {cell.听法 === "latest" ? "听最新触发分重裁" : "听按下前旧触发分"}
          </span>
          <span className={`tag ${cell.状态 === "待回执" ? "tag-pending" : "tag-done"}`}>
            {fmt(cell.状态)}
          </span>
        </span>
        <span className="muted">
          节点 {fmt(cell.节点)} · 目标 {cell.目标?.proc_name}（id={cell.目标?.proc_id}）
        </span>
      </div>

      <div className="five-grid">
        <Cell testid={`${prefix}-old-trigger`} label="① 旧触发分拓印（按下瞬间抄录）" value={fmt(five.旧触发分拓印)} />
        <Cell testid={`${prefix}-new-trigger`} label="② 新触发分（中途改阈后）" value={fmt(five.新触发分)} />
        <Cell testid={`${prefix}-receipt`} label="③ 回执成败" value={fmt(receipt)} tone={receiptTone} wide />
        <Cell testid={`${prefix}-alive`} label="④ 存活态（收口同事务落定）" value={fmt(alive)} tone={aliveTone} />
        <Cell
          testid={`${prefix}-pressure`}
          label="⑤ 现压分（按下 / 改阈 / 收口前 / 收口后 / 当前）"
          value={
            <span className="pressure-chain">
              <b>{fmt(cur.按下瞬间)}</b>
              <i>→</i>
              {fmt(cur.改阈时刻)}
              <i>→</i>
              {fmt(cur.收口前)}
              <i>→</i>
              <span className={cur.收口后 === null || cur.收口后 === undefined ? "muted" : "ok"}>
                {fmt(cur.收口后)}
              </span>
              <i>｜当前</i>
              <span>{fmt(cur.当前实测)}</span>
            </span>
          }
          wide
        />
      </div>

      <div className="five-meta">
        <div>
          <span className="meta-k">可杀首位抄录</span>
          {first.name ? `${first.id} ${first.name}（可杀=${first.可杀}）` : "-"}
        </div>
        <div>
          <span className="meta-k">时间窗</span>
          按下 {fmt(tw.按下时刻)}
          {"　→　"}改阈 {fmt(tw.改阈时刻)}
          {"　→　"}回执 {fmt(tw.回执时刻)}
          <span className={`tag ${tw.改阈落在按下与回执之间 === "是" ? "tag-done" : "tag-muted"}`}
            data-testid={`${prefix}-window-in`}>
            改阈落在按下与回执之间：{fmt(tw.改阈落在按下与回执之间)}
          </span>
          {tw.rule_change_id ? <span className="muted">（改阈拓印 #{tw.rule_change_id}）</span> : null}
        </div>
        {verdict.依据 ? (
          <div className={`basis ${verdict.阈判 === "线下" ? "basis-off" : "basis-on"}`} data-testid={`${prefix}-basis`}>
            裁决（{fmt(verdict.阈判)}）：{verdict.依据}
          </div>
        ) : null}
        {payload.串 ? (
          <div className="mono-wrap" data-testid={`${prefix}-payload`}>
            <span className="meta-k">按下载荷（{payload.长度} 字符）</span>
            <code>{payload.串}</code>
          </div>
        ) : null}
        {evidence.串 ? (
          <div className="mono-wrap">
            <span className="meta-k">旁证串（{evidence.长度 ?? "-"} 字符）</span>
            <code>{evidence.串}</code>
          </div>
        ) : null}
      </div>
    </div>
  );
}
