import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";

const OPEN_KEY = "pk_open_order_id";

export default function Rules() {
  const [data, setData] = useState(null);          // /压规
  const [pressure, setPressure] = useState(null);  // /压感
  const [changes, setChanges] = useState([]);      // /压规/拓印
  const [trigger, setTrigger] = useState("85");
  const [sortKey, setSortKey] = useState("oom_score");
  const [listenMode, setListenMode] = useState("press");
  const [orderId, setOrderId] = useState("");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const r = data?.压规 || {};
  const side = data?.旁读 || [];
  const latestChange = changes[0] || null;
  const curScore = pressure?.压感?.score ?? null;
  const curTh = r.trigger_score ?? null;
  const belowNow = curScore !== null && curTh !== null && Number(curScore) >= Number(curTh);

  const syncOrderFromStorage = () => {
    const oid = localStorage.getItem(OPEN_KEY) || "";
    setOrderId(oid);
    return oid;
  };

  const load = async () => {
    try {
      setErr("");
      const [d, ch, pr] = await Promise.all([
        api("/压规"),
        api("/压规/拓印"),
        api("/压感"),
      ]);
      setData(d);
      setChanges(ch.改阈拓印 || []);
      setPressure(pr);
      const rr = d.压规 || {};
      setTrigger(String(rr.trigger_score ?? 85));
      setSortKey(rr.sort_key || "oom_score");
      setListenMode(rr.listen_mode || "press");
      syncOrderFromStorage();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => { load(); /* 从处决页带回票号 */ const t = window.setInterval(syncOrderFromStorage, 1000); return () => window.clearInterval(t); }, []);

  const patch = async (body, { withTrigger = false } = {}) => {
    setBusy(true);
    setErr("");
    try {
      const payload = { ...body };
      // 改触发分的主写入：带上处决页在途票号（后端也会自动挂最近一张待回执票）
      if (withTrigger) {
        payload.trigger_score = Number(trigger);
        payload.sort_key = sortKey;
        payload.listen_mode = listenMode;
        const oid = Number(orderId || localStorage.getItem(OPEN_KEY) || 0);
        if (oid > 0) payload.order_id = oid;
      }
      const resp = await api("/压规", { method: "POST", body: JSON.stringify(payload) });
      if (resp?.改阈) {
        const linked = resp.改阈.order_id;
        setMsg(`改阈已留痕：${resp.改阈.old_trigger} → ${resp.改阈.new_trigger}（差 ${resp.改阈.delta}），` +
          (linked ? `已挂处决票 #${linked}（改阈时刻 ${resp.改阈.at}）` : "未找到待回执票，已留痕待收口补挂"));
        window.setTimeout(() => setMsg(""), 8000);
      } else if (withTrigger) {
        setMsg("压规已写入（触发分未变化，未生成改阈拓印）");
        window.setTimeout(() => setMsg(""), 5000);
      } else {
        setMsg("压规已写入");
        window.setTimeout(() => setMsg(""), 4000);
      }
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  };

  const switchNode = async (nodeId) => {
    try {
      setErr("");
      await api("/节点/切换", { method: "POST", body: JSON.stringify({ node_id: nodeId }) });
      setMsg(`已切换活动节点为 ${nodeId}（节点级压规互不带走）`);
      await load();
    } catch (e) { setErr(String(e.message || e)); }
  };

  return (
    <div>
      <h1>压规 · 触发分中途改线</h1>
      <p className="lead">
        本题只做一件事：在处决<b>按下之后、回执之前</b>的同一时间窗内把触发分调高到高于现压
        （基线 85 ＜ 现压 90.3 → 抬到 96）。改阈前后两帧同卡可截，拓印与票证按毫秒时间窗对得上。
        护名、限流、半压、水位、急释均不参与本题触发分重裁。
      </p>

      {err && <div className="err" data-testid="rules-error">{err}</div>}
      {msg && <div className="ok banner" data-testid="rules-msg">{msg}</div>}

      <div className="grid">
        <div className="card"><h2>当前节点</h2><div className="metric" data-testid="current-node">节点 {data?.节点 ?? "-"}</div></div>
        <div className="card"><h2>当前触发分</h2><div className="metric" data-testid="rules-current-trigger">{curTh ?? "-"}</div></div>
        <div className="card"><h2>当前现压分</h2><div className="metric">{curScore ?? "-"}</div></div>
        <div className="card">
          <h2>现压 vs 触发分</h2>
          <div className={`metric ${belowNow ? "kill" : "ok"}`} data-testid="rules-pressure-line">
            {curScore === null || curTh === null ? "-" : belowNow ? "现压在线上" : "现压已线下"}
          </div>
          <div className="muted">{curScore ?? "-"} {belowNow ? "≥" : "<"} {curTh ?? "-"}</div>
        </div>
      </div>

      {/* 改触发分控件 —— 对拍先红项：必须存在 */}
      <div className="card" style={{ marginTop: 12 }} data-testid="rules-control-card">
        <h2>改触发分（中途改高 · 与处决票同一时间窗）</h2>
        <div className="row rules-write-row">
          <label className="field">
            <span>新触发分（题面抬到 96，须高于现压 {curScore ?? "?"}）</span>
            <input
              type="number"
              step="0.1"
              data-testid="trigger-input"
              value={trigger}
              onChange={(e) => setTrigger(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") patch({}, { withTrigger: true }); }}
            />
          </label>
          <label className="field">
            <span>排序键</span>
            <select data-testid="sort-key-select" value={sortKey} onChange={(e) => setSortKey(e.target.value)}>
              <option value="oom_score">oom_score（OOM分降序）</option>
              <option value="rss_mb">rss_mb（RSS降序）</option>
              <option value="started_at">started_at（启动时间）</option>
            </select>
          </label>
          <label className="field">
            <span>本节点默认听法（新按下的票预选）</span>
            <select data-testid="rules-listen-mode" value={listenMode} onChange={(e) => setListenMode(e.target.value)}>
              <option value="press">press · 听按下前旧触发分</option>
              <option value="latest">latest · 听最新触发分重裁</option>
            </select>
          </label>
          <label className="field">
            <span>挂接处决票号（自动读处决页在途票，可手改）</span>
            <input
              type="number"
              data-testid="order-id-input"
              value={orderId}
              placeholder="留空则后端自动挂最近待回执票"
              onChange={(e) => setOrderId(e.target.value)}
            />
          </label>
          <button
            className="primary big"
            data-testid="rules-write-btn"
            onClick={() => patch({}, { withTrigger: true })}
            disabled={busy}
          >
            {busy ? "写入中…" : "写入改阈（留痕并挂票）"}
          </button>
          <button onClick={load} data-testid="rules-refresh-btn">刷新</button>
          <button className="ghost" onClick={syncOrderFromStorage} data-testid="rules-pull-order-btn">从处决页带回票号</button>
        </div>
        <div className="muted">
          操作时序：先在<Link to="/kill">处决页</Link>「按下处决」拿到票号（本框自动带入）→ 回到本页把触发分改成
          <b className="kill2"> 96 </b>并写入 → 立刻回<Link to="/kill">处决页</Link>「收口取回执」。
          毫秒时间戳会证明改阈落在按下与回执之间。
        </div>
        <div className="row">
          <button onClick={() => patch({ frozen: r.frozen === "是" ? "否" : "是" })} data-testid="rules-frozen-btn">
            {r.frozen === "是" ? "解冻压规" : "冻结压规（硬门槛，勿用于本题冒充重裁）"}
          </button>
          <button
            onClick={() => patch({ allow_kill: r.allow_kill === "是" ? "否" : "是", throttle_only: r.allow_kill === "是" ? "是" : "否" })}
            data-testid="rules-allow-kill-btn"
          >
            {r.allow_kill === "是" ? "切换为仅限流禁处决（旁证门槛）" : "恢复允许处决"}
          </button>
          <button onClick={() => patch({ throttle_only: r.throttle_only === "是" ? "否" : "是" })} data-testid="rules-throttle-only-btn">
            切换 throttle_only={r.throttle_only || "否"}
          </button>
        </div>
      </div>

      {/* 前后两帧同窗 */}
      <div className="card" style={{ marginTop: 12 }} data-testid="frames-card">
        <h2>改触发分前后两帧（同一条改阈拓印 · 同窗可截）</h2>
        {latestChange ? (
          <div className="frames" data-testid="two-frames">
            <div className="frame frame-before" data-testid="frame-before">
              <div className="frame-tag">帧 A · 改前（按下时旧触发分）</div>
              <div className="frame-value">{latestChange.old_trigger}</div>
              <div className="muted">压规触发分旧线 · 按下瞬间现压对照见处决票①⑤</div>
              <div className="frame-time">拓印行时刻（写入拍）：{latestChange.at}</div>
              <div className="frame-time mono">at_ms={latestChange.at_ms}</div>
            </div>
            <div className="frame-mid">
              <div className="frame-arrow">{latestChange.delta >= 0 ? "▲ 调高" : "▼ 调低"} {latestChange.delta}</div>
              <div className="muted">改阈时刻现压：<b>{latestChange.pressure_at_change}</b></div>
              <div className="muted">挂票：#{latestChange.order_id ?? "-"}</div>
            </div>
            <div className="frame frame-after" data-testid="frame-after">
              <div className="frame-tag">帧 B · 改后（最新触发分）</div>
              <div className="frame-value kill2">{latestChange.new_trigger}</div>
              <div className="muted">新线 {latestChange.new_trigger} {Number(latestChange.pressure_at_change) < Number(latestChange.new_trigger) ? "＞ 改阈时刻现压，现压已落线下" : "≤ 改阈时刻现压"}</div>
              <div className="frame-time">写入时刻：{latestChange.at}</div>
              <div className="frame-time mono">at_ms={latestChange.at_ms}</div>
            </div>
          </div>
        ) : (
          <div className="muted" data-testid="frames-empty">
            尚无改阈拓印。请在上方把触发分从 {curTh ?? 85} 调高到高于现压（如 96）并写入，本卡将同窗呈现前后两帧。
          </div>
        )}
      </div>

      <div className="grid" style={{ marginTop: 12 }}>
        {/* 改阈拓印表 */}
        <div className="card" data-testid="changes-card">
          <h2>改阈拓印（rule_changes）</h2>
          <div className="table-scroll">
            <table data-testid="changes-table">
              <thead><tr><th>#</th><th>节点</th><th>旧→新</th><th>差</th><th>改阈现压</th><th>挂票</th><th>时刻</th></tr></thead>
              <tbody>
                {changes.map((c) => (
                  <tr key={c.id} data-testid={`change-row-${c.id}`}>
                    <td>{c.id}</td>
                    <td>{c.node_id}</td>
                    <td>{c.old_trigger} → <b className="kill2">{c.new_trigger}</b></td>
                    <td className={c.delta >= 0 ? "bad" : "ok"}>{c.delta >= 0 ? "+" : ""}{c.delta}</td>
                    <td>{c.pressure_at_change}</td>
                    <td>{c.order_id ?? "-"}</td>
                    <td className="mono-cell">{c.at}</td>
                  </tr>
                ))}
                {!changes.length ? <tr><td colSpan={7} className="muted">暂无改阈记录</td></tr> : null}
              </tbody>
            </table>
          </div>
        </div>

        {/* 备节点旁读：差记〇 */}
        <div className="card" data-testid="side-read-card">
          <h2>各节点压规旁读（备节点不被带走 · 差记〇）</h2>
          <div className="table-scroll">
            <table data-testid="side-read-table">
              <thead><tr><th>节点</th><th>当前阈</th><th>听法</th><th>累计改动差</th><th>改次</th><th>末次新阈</th><th>态</th></tr></thead>
              <tbody>
                {side.map((n) => {
                  const isStandby = Number(n.node_id) !== Number(data?.节点);
                  return (
                    <tr key={n.node_id} data-testid={`side-read-node-${n.node_id}`} className={isStandby && Number(n.累计改动差) === 0 ? "standby-zero" : ""}>
                      <td>{n.节点}（{n.node_id}）</td>
                      <td>{n.trigger_score}</td>
                      <td>{n.listen_mode === "latest" ? "听最新" : "听旧"}</td>
                      <td className={Number(n.累计改动差) === 0 ? "ok" : "bad"}>{n.累计改动差}</td>
                      <td>{n.改阈次数}</td>
                      <td>{n.末次新阈 ?? "-"}</td>
                      <td>{n.active === "是" ? <span className="tag tag-done">活动</span> : <span className="tag tag-muted">备用</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="muted" style={{ marginTop: 8 }} data-testid="standby-zero-note">
            主节点改高到 96 后，备节点触发分仍为基线 85、累计改动差 0、改阈次数 0 —— 节点级压规互不带入。
          </div>
          <h2 style={{ marginTop: 14 }}>节点切换（节点级压规 / 候选 / 票证均按节点隔离）</h2>
          <div className="row">
            {side.map((n) => (
              <button key={n.node_id} className={n.active === "是" ? "primary" : "ghost"}
                data-testid={`node-switch-${n.node_id}`}
                onClick={() => switchNode(n.node_id)}>
                切到{n.节点}（id={n.node_id}）
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
