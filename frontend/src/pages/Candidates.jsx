import React, { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";

export default function Candidates() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);
  const load = async () => {
    setLoading(true);
    try { setErr(""); setData(await api("/候选")); }
    catch (e) { setErr(String(e.message || e)); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);

  const cands = data?.候选 || [];
  const rules = data?.压规 || {};
  const pressure = data?.压感 || {};
  const firstKillable = useMemo(() => cands.find((c) => c.可杀 === "是") || null, [cands]);
  const score = pressure.score ?? (cands[0]?.现压分 ?? null);
  const th = rules.trigger_score ?? (cands[0]?.当前触发分 ?? null);

  return (
    <div>
      <h1>候选</h1>
      <p className="lead">
        按压规排序键排出可杀队列，受护进程沉底。题面起手：<b className="bad">可杀首位是「批跑-乙」</b>，
        基线触发分 85 低于现压 90.3（线上）。本表「当前阈线」只是旁读；某笔处决的成败以票上所听模式的重裁为准。
      </p>
      {err && <div className="err" data-testid="candidates-error">{err}</div>}

      <div className="card threshold-banner" data-testid="candidates-threshold-banner">
        <div className="tb-item">
          <span className="meta-k">可杀首位（按下前抄录对象）</span>
          <b className="tb-first" data-testid="first-killable-name">
            {firstKillable ? `${firstKillable.id} ${firstKillable.name}` : "无"}
          </b>
          <span className="muted">OOM {firstKillable?.oom_score} · RSS {firstKillable?.rss_mb}MB · 可杀={firstKillable?.可杀 ?? "-"}</span>
        </div>
        <div className="tb-item">
          <span className="meta-k">基线触发分</span>
          <b data-testid="candidates-trigger">{th ?? "-"}</b>
        </div>
        <div className="tb-item">
          <span className="meta-k">当前现压分</span>
          <b>{score ?? "-"}</b>
        </div>
        <div className="tb-item">
          <span className="meta-k">阈关系（旁读）</span>
          <b className={score !== null && th !== null && Number(score) >= Number(th) ? "bad" : "ok"} data-testid="candidates-line">
            {score === null || th === null ? "-" : Number(score) >= Number(th) ? `现压${score} ≥ 阈${th} · 过线` : `现压${score} < 阈${th} · 线下`}
          </b>
        </div>
        <Link to="/kill" className="btn primary" data-testid="goto-kill-btn">去处决页按下 →</Link>
      </div>

      <div className="muted" style={{ marginBottom: 10 }} data-testid="candidates-meta">
        节点 {data?.节点 ?? "-"} · 排序键 {rules.sort_key || "-"} · 压规听法 {rules.listen_mode || "press"}
        （刷新本表可在收口后核对「批跑-乙」存活与可杀标志是否跟听法变化）
      </div>
      <div className="card">
        <div className="table-scroll">
          <table data-testid="candidates-table">
            <thead>
              <tr>
                <th>ID</th><th>进程</th><th>RSS(MB)</th><th>OOM分</th><th>受护</th><th>可杀</th>
                <th>现压分</th><th>当前触发分</th><th>当前阈线</th><th>群组</th>
              </tr>
            </thead>
            <tbody>
              {cands.map((r, idx) => (
                <tr key={r.id} data-testid={`cand-row-${r.id}`} className={firstKillable && r.id === firstKillable.id ? "row-first" : ""}>
                  <td>{r.id}{firstKillable && r.id === firstKillable.id ? <span className="tag tag-killfirst" data-testid="first-killable-tag">可杀首位</span> : null}</td>
                  <td>{r.name}</td>
                  <td>{r.rss_mb}</td>
                  <td>{r.oom_score}</td>
                  <td>{r.受护}</td>
                  <td className={r.可杀 === "是" ? "bad" : "ok"} data-testid={`cand-killable-${r.id}`}>{r.可杀}</td>
                  <td>{r.现压分 ?? "-"}</td>
                  <td>{r.当前触发分 ?? "-"}</td>
                  <td className={r.当前阈线 === "过线" ? "bad" : "ok"} data-testid={`cand-line-${r.id}`}>{r.当前阈线 ?? "-"}</td>
                  <td>{r.group_id}</td>
                </tr>
              ))}
              {!cands.length ? <tr><td colSpan={10} className="muted">无候选进程</td></tr> : null}
            </tbody>
          </table>
        </div>
      </div>
      <div className="row">
        <button onClick={load} disabled={loading} data-testid="candidates-refresh-btn">{loading ? "刷新中…" : "刷新候选（收口后核对存活/可杀）"}</button>
        <Link to="/rules" className="btn ghost" data-testid="goto-rules-btn">去压规改阈 →</Link>
      </div>
    </div>
  );
}
