import React, { useEffect, useState } from "react";
import { api } from "../api";
import FiveCells from "../components/FiveCells";

export default function Evidence() {
  const [nodeId, setNodeId] = useState(""); // "" = 活动节点
  const [bag, setBag] = useState("");       // "" = 全部袋
  const [tickets, setTickets] = useState([]);
  const [changes, setChanges] = useState([]);
  const [nodes, setNodes] = useState([]);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    setErr("");
    try {
      const q = new URLSearchParams();
      if (nodeId !== "") q.set("node_id", nodeId);
      if (bag) q.set("bag", bag);
      const qs = q.toString() ? `?${q.toString()}` : "";
      const [t, c, n] = await Promise.all([
        api(`/处决/拓印${qs}`),
        api(nodeId === "" ? "/压规/拓印" : `/压规/拓印?node_id=${encodeURIComponent(nodeId)}`),
        api("/节点"),
      ]);
      setTickets(t.票证 || []);
      setChanges(c.改阈拓印 || []);
      setNodes(n.节点 || []);
      if (nodeId === "" && n.当前) setNodeId(String(n.当前));
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); /* 切换筛选时重载 */ }, [nodeId, bag]);

  return (
    <div>
      <h1>笔证 · 五格拓印总览</h1>
      <p className="lead">
        所有处决票与改阈拓印均落在 SQLite（<code>kill_orders</code> / <code>rule_changes</code>）。
        进程重启 / 容器重建后，旧触发分、新触发分、回执成败、存活、现压五格仍在本页原样可读；
        两听法各是各的票，账实只跟票上固化的听法走。
      </p>

      {err && <div className="err" data-testid="evidence-error">{err}</div>}

      <div className="row evidence-filters" data-testid="evidence-filters">
        <label className="field inline">
          <span>节点</span>
          <select value={nodeId} onChange={(e) => setNodeId(e.target.value)} data-testid="evidence-node-filter">
            <option value="">活动节点</option>
            {nodes.map((n) => <option key={n.id} value={String(n.id)}>{n.name}（id={n.id}）{n.active === "是" ? "·活动" : ""}</option>)}
          </select>
        </label>
        <label className="field inline">
          <span>袋</span>
          <select value={bag} onChange={(e) => setBag(e.target.value)} data-testid="evidence-bag-filter">
            <option value="">全部袋</option>
            <option value="main">main（主路径）</option>
            <option value="定阈2甲">定阈2甲（对照夹具另袋）</option>
          </select>
        </label>
        <button onClick={load} disabled={loading} data-testid="evidence-refresh-btn">{loading ? "重读中…" : "重读拓印"}</button>
        <span className="muted" data-testid="evidence-count">处决票 {tickets.length} 笔 · 改阈拓印 {changes.length} 条</span>
      </div>

      {/* 改阈时间线对照 */}
      <div className="card" style={{ marginBottom: 12 }} data-testid="evidence-changes-card">
        <h2>改阈拓印时间线（含挂票与毫秒时刻）</h2>
        <div className="table-scroll">
          <table data-testid="evidence-changes-table">
            <thead><tr><th>改阈#</th><th>节点</th><th>旧触发分</th><th>新触发分</th><th>差</th><th>改阈时刻现压</th><th>挂票</th><th>时刻(秒)</th><th>at_ms</th></tr></thead>
            <tbody>
              {changes.map((c) => (
                <tr key={c.id}>
                  <td>{c.id}</td><td>{c.node_id}</td>
                  <td>{c.old_trigger}</td><td className="kill2">{c.new_trigger}</td>
                  <td className={c.delta >= 0 ? "bad" : "ok"}>{c.delta >= 0 ? "+" : ""}{c.delta}</td>
                  <td>{c.pressure_at_change}</td>
                  <td>{c.order_id ?? "-"}</td>
                  <td className="mono-cell">{c.at}</td>
                  <td className="mono-cell">{c.at_ms}</td>
                </tr>
              ))}
              {!changes.length ? <tr><td colSpan={9} className="muted">该节点暂无改阈拓印</td></tr> : null}
            </tbody>
          </table>
        </div>
      </div>

      {tickets.length === 0 ? (
        <div className="card muted" data-testid="evidence-empty">当前筛选下尚无处决票。先到「处决」页按下一笔，或运行 <code>bash scripts/verify.sh</code> 生成全套对拍票证。</div>
      ) : (
        tickets.map((t) => (
          <div className="card evidence-ticket" key={t.票号} data-testid={`evidence-ticket-${t.票号}`}>
            <FiveCells cell={t} prefix={`ev-${t.票号}`} />
          </div>
        ))
      )}
    </div>
  );
}
