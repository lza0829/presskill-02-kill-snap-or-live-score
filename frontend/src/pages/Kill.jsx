import React, { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import FiveCells from "../components/FiveCells";

const OPEN_KEY = "pk_open_order_id";
const META_KEY = "pk_open_meta";

export default function Kill() {
  const [cands, setCands] = useState([]);
  const [receipts, setReceipts] = useState([]);
  const [tickets, setTickets] = useState([]);
  const [procId, setProcId] = useState("");
  const [mode, setMode] = useState("press");
  const [current, setCurrent] = useState(null); // 正在操作/查看的票证（five_cells）
  const [control, setControl] = useState(null);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState({ press: false, close: false, legacy: false, control: false });

  const firstKillable = useMemo(
    () => cands.find((c) => c.可杀 === "是") || null,
    [cands]
  );
  const selected = useMemo(
    () => cands.find((c) => String(c.id) === String(procId)) || null,
    [cands, procId]
  );

  const loadBase = async () => {
    const [k, c, t] = await Promise.all([
      api("/处决"),
      api("/候选"),
      api("/处决/拓印"),
    ]);
    setReceipts(k.回执 || []);
    setCands(c.候选 || []);
    setTickets(t.票证 || []);
    if (!procId && c.候选?.length) {
      const first = c.候选.find((x) => x.可杀 === "是") || c.候选[0];
      setProcId(String(first.id));
    }
    // 节点默认听法只作为按下时的预选，本票听法以按下所选为准
    const nodeMode = c.压规?.listen_mode;
    if (nodeMode === "latest" || nodeMode === "press") setMode(nodeMode);
    return c;
  };

  // 恢复尚未回执的在途票（localStorage 交接给压规页；刷新/重开页面后仍可收口）
  const restoreOpen = async () => {
    let oid = localStorage.getItem(OPEN_KEY);
    try {
      if (oid) {
        const cell = await api(`/处决/五格?order_id=${encodeURIComponent(oid)}`);
        setCurrent(cell);
        if (cell?.目标?.proc_id) setProcId(String(cell.目标.proc_id));
        if (cell?.听法) setMode(cell.听法);
        return;
      }
      const pend = await api("/处决/在途");
      const p = (pend.在途 || [])[0];
      if (p) {
        setCurrent(p);
        localStorage.setItem(OPEN_KEY, String(p.票号));
        if (p?.目标?.proc_id) setProcId(String(p.目标.proc_id));
        if (p?.听法) setMode(p.听法);
      }
    } catch {
      localStorage.removeItem(OPEN_KEY);
    }
  };

  useEffect(() => {
    (async () => {
      try {
        setErr("");
        await loadBase();
        await restoreOpen();
      } catch (e) {
        setErr(String(e.message || e));
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const flash = (text) => {
    setMsg(text);
    window.setTimeout(() => setMsg(""), 6000);
  };

  // 第一拍：按下处决 —— 抄旧触发分/现压/可杀首位，开待回执票，不落杀
  const press = async () => {
    if (!procId) { setErr("请先选择处决目标"); return; }
    setBusy((b) => ({ ...b, press: true }));
    setErr("");
    try {
      // 键序 proc_id,listen,bag 与后端 canonical_payload / 核对脚本完全一致（43/44 字符）
      const body = JSON.stringify({ proc_id: Number(procId), listen: mode, bag: "main" });
      const r = await api("/处决/按下", { method: "POST", body });
      setCurrent(r.票);
      localStorage.setItem(OPEN_KEY, String(r.票号));
      localStorage.setItem(META_KEY, JSON.stringify({ mode, proc_id: Number(procId), at: Date.now() }));
      flash(`已按下：票#${r.票号} 待回执。请立刻到「压规」页把触发分调高到高于现压（如 96），再回本页收口。`);
      await loadBase();
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy((b) => ({ ...b, press: false }));
    }
  };

  // 末拍：收口取回执 —— 严格按本票记录的那一种听法重裁，回执与存活同事务落定
  const close = async () => {
    if (!current?.票号) { setErr("没有待收口的票，请先按下处决"); return; }
    setBusy((b) => ({ ...b, close: true }));
    setErr("");
    try {
      const r = await api("/处决/收口", {
        method: "POST",
        body: JSON.stringify({ order_id: current.票号 }),
      });
      setCurrent(r.票);
      localStorage.removeItem(OPEN_KEY);
      flash(`回执：${r.结果}（本次收口=${r.本次收口 ? "是" : "否·幂等"}）`);
      await loadBase();
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy((b) => ({ ...b, close: false }));
    }
  };

  const refreshTicket = async () => {
    if (!current?.票号) return;
    try {
      const cell = await api(`/处决/五格?order_id=${encodeURIComponent(current.票号)}`);
      setCurrent(cell);
      await loadBase();
    } catch (e) { setErr(String(e.message || e)); }
  };

  // 旧契约一键处决（按下+收口同事务，无中途改阈窗口；仅作兼容，不是本题主路径）
  const legacyKill = async () => {
    if (!procId) { setErr("请先选择处决目标"); return; }
    setBusy((b) => ({ ...b, legacy: true }));
    setErr("");
    try {
      const r = await api("/处决", {
        method: "POST",
        body: JSON.stringify({ proc_id: Number(procId), listen: mode, bag: "main" }),
      });
      setCurrent(r.笔);
      localStorage.removeItem(OPEN_KEY);
      flash(`一键处决（旧契约）：${r.结果} · ${r.进程} · 压感分 ${r.压感分}`);
      await loadBase();
    } catch (e) { setErr(String(e.message || e)); }
    finally { setBusy((b) => ({ ...b, legacy: false })); }
  };

  // 对照夹具：定阈2甲 —— 不改触发分、只处决编译器-甲，独立袋绳与旁证串
  const runControl = async () => {
    setBusy((b) => ({ ...b, control: true }));
    setErr("");
    try {
      const r = await api("/夹具/定阈2甲", { method: "POST", body: JSON.stringify({}) });
      setControl(r);
      flash(`定阈2甲对照完成：${r.结果}；旁证串与处决乙载荷长度差 ${r.长度差}`);
      await loadBase();
    } catch (e) { setErr(String(e.message || e)); }
    finally { setBusy((b) => ({ ...b, control: false })); }
  };

  const viewTicket = (cell) => {
    setCurrent(cell);
    if (cell?.目标?.proc_id) setProcId(String(cell.目标.proc_id));
    if (cell?.听法) setMode(cell.听法);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const pending = current?.状态 === "待回执";

  return (
    <div>
      <h1>处决 · 按下 → 改阈 → 收口</h1>
      <p className="lead">
        本题一笔只听一种：<b className="frost">听按下前旧触发分</b>（按下瞬间抄关系，新阈不得否决）或
        <b className="kill2"> 听最新触发分</b>（收口前按最新阈重裁，线下则落杀不得成立）。
        走法：候选页确认可杀首位是「批跑-乙」→ 本页选听法并<b>按下处决</b> →
        <Link to="/rules">压规页</Link> 同拍把触发分调高到高于现压 → 回本页<b>收口取回执</b> →
        回<Link to="/candidates">候选</Link>刷新看可杀标志是否跟听法。
      </p>

      <div className="runbook" data-testid="runbook">
        <span className="rb-step"><i>1</i>候选确认可杀首位</span>
        <span className="rb-arrow">→</span>
        <span className="rb-step"><i>2</i>本页按下处决（拓印五格）</span>
        <span className="rb-arrow">→</span>
        <span className="rb-step"><i>3</i>压规同拍调高触发分&gt;现压</span>
        <span className="rb-arrow">→</span>
        <span className="rb-step"><i>4</i>回本页收口取回执·核对五格</span>
      </div>

      {err && <div className="err" data-testid="kill-error">{err}</div>}
      {msg && <div className="ok banner" data-testid="kill-msg">{msg}</div>}

      <div className="grid kill-top-grid">
        <div className="card" data-testid="press-card">
          <h2>第一拍 · 按下处决（只开待回执票，不落杀）</h2>
          <div className="row">
            <label className="field">
              <span>处决目标（默认可杀首位）</span>
              <select
                data-testid="proc-select"
                value={procId}
                onChange={(e) => setProcId(e.target.value)}
              >
                {cands.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.id} {c.name} RSS{c.rss_mb} OOM{c.oom_score}
                    {c.可杀 === "是" ? " · 可杀" : ` · ${c.受护 ? "受护" : "不可杀"}`}
                    {c.id === firstKillable?.id ? " · 可杀首位" : ""}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>本笔听法（一次只听一种，票上固化）</span>
              <select
                data-testid="listen-mode"
                value={mode}
                onChange={(e) => setMode(e.target.value)}
              >
                <option value="press">press · 听按下前旧触发分</option>
                <option value="latest">latest · 听最新触发分重裁</option>
              </select>
            </label>
          </div>
          {selected ? (
            <div className="muted press-context" data-testid="selected-context">
              选中 {selected.name}：当前现压 <b>{selected.现压分}</b> · 当前触发分 <b>{selected.当前触发分}</b> ·
              按当前阈线 <span className={selected.当前阈线 === "过线" ? "bad" : "ok"}>{selected.当前阈线}</span>
              {selected.id === firstKillable?.id ? "　｜　即候选页可杀首位（题面：批跑-乙）" : null}
            </div>
          ) : null}
          <div className="listen-hint" data-testid="listen-hint">
            {mode === "press"
              ? "听旧：按下瞬间把「旧触发分 + 现压 + 可杀首位」拓印入票；中途把阈调高到 96（现压 90.3 落线下）也不能否决本笔，收口按 90.3≥85 成功落杀。"
              : "听最新：按下只开票不裁决；收口前必须按最新触发分相对现压重裁；若现压已低于新阈（90.3<96），回执失败且存活保持「是」。"}
          </div>
          <div className="row">
            <button
              className="primary big"
              data-testid="kill-press-btn"
              id="kill-button"
              onClick={press}
              disabled={busy.press}
            >
              {busy.press ? "按下中…" : `按下处决${selected ? ` · ${selected.name}` : ""}`}
            </button>
            <button onClick={loadBase} data-testid="kill-refresh-list">刷新台账</button>
            <button className="ghost" onClick={legacyKill} disabled={busy.legacy} data-testid="kill-legacy-btn">
              {busy.legacy ? "执行中…" : "一键直接处决（旧契约·无改阈窗口）"}
            </button>
          </div>
          <div className="muted">
            按下载荷规范化串 <code>{`{"proc_id":${Number(procId) || "?"},"listen":"${mode}","bag":"main"}`}</code>
            （与票内 payload 同序同长，供载荷长度对拍）
          </div>
        </div>

        <div className="card" data-testid="control-card">
          <h2>对照夹具 · 定阈2甲（另袋 · 不改触发分只处决）</h2>
          <p className="muted">
            与主路径「批跑-乙」分袋绳、分旁证串；本夹具不改触发分，只处决「编译器-甲」。
            旁证串与处决乙载荷串长度差须 ≥ 2 字符。
          </p>
          <div className="row">
            <button className="primary" data-testid="control-2jia-btn" onClick={runControl} disabled={busy.control}>
              {busy.control ? "夹具执行中…" : "执行 定阈2甲 对照"}
            </button>
          </div>
          {control ? (
            <div className="control-result" data-testid="control-result">
              <div>结果：<span className={String(control.结果).startsWith("成功") ? "ok" : "bad"}>{control.结果}</span></div>
              <div>袋：<span className="tag tag-fixture">{control.袋}</span></div>
              <div className="mono-wrap" data-testid="control-rope"><span className="meta-k">袋绳</span><code>{control.袋绳}</code></div>
              <div className="mono-wrap" data-testid="control-evidence"><span className="meta-k">旁证串（{control.旁证串长度} 字符）</span><code>{control.旁证串}</code></div>
              <div className="len-gap" data-testid="control-len-gap">
                处决乙载荷长度 <b>{control.处决乙载荷长度}</b> ｜ 定阈2甲旁证串长度 <b>{control.旁证串长度}</b> ｜
                长度差 <b className={control["长度差达标(>=2)"] ? "ok" : "bad"} data-testid="control-gap-num">{control.长度差}</b>
                <span className={control["长度差达标(>=2)"] ? "ok" : "bad"}>
                  （≥2：{control["长度差达标(>=2)"] ? "达标" : "不达标"}）
                </span>
              </div>
              <FiveCells cell={control.票} prefix="ctrl" />
            </div>
          ) : (
            <div className="muted">尚未执行对照夹具。建议主笔按下/收口前后各跑一次，或在独立库上由 verify.sh 对拍。</div>
          )}
        </div>
      </div>

      {current ? (
        <div className="card ticket-panel" data-testid="ticket-panel">
          <div className="ticket-actions row">
            <h2 style={{ margin: 0 }}>本笔五格核对（冷启动后仍可读）</h2>
            <span style={{ flex: 1 }} />
            <button className="ghost" onClick={refreshTicket} data-testid="ticket-refresh-btn">重读五格</button>
            <button
              className="primary big"
              data-testid="kill-close-btn"
              onClick={close}
              disabled={!pending || busy.close}
              title={pending ? "按票上所听模式收口并出回执" : "该票已收口（幂等，不二次落杀）"}
            >
              {busy.close ? "收口中…" : pending ? "收口取回执（末拍）" : `已收口 · ${current.状态}`}
            </button>
          </div>
          {pending ? (
            <div className="close-hint" data-testid="close-hint">
              票 #{current.票号} 仍在「待回执」。现在请到
              <Link to="/rules"> 压规页 </Link>把触发分改成高于现压（题面抬到 96）并点「写入改阈」——
              改阈会自动挂到本票时间窗；改完回本页点上方「收口取回执」。
            </div>
          ) : null}
          <FiveCells cell={current} prefix="cell" />
        </div>
      ) : (
        <div className="card empty-ticket" data-testid="ticket-empty">
          尚无在操作的处决票。在上方选择「批跑-乙」与听法后点「按下处决」，五格拓印将出现在这里。
        </div>
      )}

      <div className="card" style={{ marginTop: 12 }}>
        <h2>处决票拓印（全部笔次 · 含另袋定阈2甲）</h2>
        <div className="table-scroll">
          <table data-testid="tickets-table">
            <thead>
              <tr><th>票号</th><th>袋</th><th>目标</th><th>听法</th><th>状态</th><th>旧阈→新阈</th><th>回执</th><th>存活</th><th>改阈在窗内</th><th>操作</th></tr>
            </thead>
            <tbody>
              {tickets.map((t) => (
                <tr key={t.票号} className={current?.票号 === t.票号 ? "row-active" : ""}>
                  <td>{t.票号}</td>
                  <td><span className="tag">{t.袋}</span></td>
                  <td>{t.目标?.proc_name}</td>
                  <td>{t.听法 === "latest" ? "听最新" : "听旧"}</td>
                  <td>{t.状态}</td>
                  <td>{t.五格?.旧触发分拓印 ?? "-"} → {t.五格?.新触发分 ?? "-"}</td>
                  <td className={String(t.五格?.回执成败 || "").startsWith("成功") ? "ok" : String(t.五格?.回执成败 || "").startsWith("失败") ? "bad" : ""}>
                    {t.五格?.回执成败 ?? "-"}
                  </td>
                  <td className={t.五格?.存活 === "否" ? "bad" : t.五格?.存活 === "是" ? "ok" : ""}>{t.五格?.存活 ?? "-"}</td>
                  <td>{t.时间窗?.改阈落在按下与回执之间 ?? "-"}</td>
                  <td><button className="mini" onClick={() => viewTicket(t)} data-testid={`view-ticket-${t.票号}`}>读五格</button></td>
                </tr>
              ))}
              {!tickets.length ? <tr><td colSpan={10} className="muted">暂无处决票</td></tr> : null}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card" style={{ marginTop: 12 }}>
        <h2>处决回执台账（kill_log）</h2>
        <div className="table-scroll">
          <table data-testid="receipts-table">
            <thead><tr><th>ID</th><th>进程</th><th>结果</th><th>所见压感分</th><th>时刻</th></tr></thead>
            <tbody>
              {receipts.map((r) => (
                <tr key={r.id}>
                  <td>{r.id}</td><td>{r.proc_name}</td>
                  <td className={String(r.result).startsWith("成功") ? "ok" : "bad"}>{r.result}</td>
                  <td>{r.score_seen}</td><td>{r.at}</td>
                </tr>
              ))}
              {!receipts.length ? <tr><td colSpan={5} className="muted">暂无回执</td></tr> : null}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
