import { useCallback, useEffect, useState } from "react";
import * as A from "../api/machineOwnership";
import "./pt.css";

const today = () => new Date().toISOString().slice(0, 10);
type Tab = "machines" | "conflicts" | "unassigned" | "tools";

function AssignDialog({ count, engineers, onClose, onSubmit }: {
    count: number; engineers: A.Engineer[]; onClose: () => void;
    onSubmit: (eng: string, date: string, reason: string) => Promise<void>;
}) {
    const [eng, setEng] = useState(""); const [date, setDate] = useState(today()); const [reason, setReason] = useState("");
    const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
    const go = async () => { setBusy(true); setErr(""); try { await onSubmit(eng, date, reason); onClose(); } catch (e: any) { setErr(e.message); setBusy(false); } };
    return (
        <div className="pt-modal" role="dialog" aria-modal="true"><div>
            <strong>Assign {count.toLocaleString()} machine(s)</strong>
            <label>New owner<input list="engs" value={eng} onChange={(e) => setEng(e.target.value.split(" · ")[0])} placeholder="Engineer code or name" />
                <datalist id="engs">{engineers.map((e) => <option key={e.eng_code} value={`${e.eng_code} · ${e.eng_name}`} />)}</datalist></label>
            <label>Effective from<input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
            <label>Reason<input value={reason} onChange={(e) => setReason(e.target.value)} /></label>
            {err && <div className="pt-err">{err}</div>}
            <div><button className="primary" disabled={!eng || busy} onClick={go}>Assign</button> <button onClick={onClose}>Cancel</button></div>
        </div></div>
    );
}

export default function MachineOwnership() {
    const [tab, setTab] = useState<Tab>("machines");
    const [flt, setFlt] = useState<{ states: string[]; engineers: A.Engineer[] }>({ states: [], engineers: [] });
    const [q, setQ] = useState<A.SearchBody>({ search: "", state: "", owner: "", status: "", page: 1, size: 50 });
    const [rows, setRows] = useState<A.MachineRow[]>([]);
    const [total, setTotal] = useState(0);
    const [sel, setSel] = useState<Set<string>>(new Set());
    const [dlg, setDlg] = useState<null | { count: number; run: (e: string, d: string, r: string) => Promise<void> }>(null);
    const [hist, setHist] = useState<{ m: string; rows: A.HistoryRow[] } | null>(null);
    const [msg, setMsg] = useState(""); const [err, setErr] = useState("");

    const refreshFilters = () => A.ownershipFilters().then(setFlt).catch((e) => setErr(e.message));
    useEffect(() => { refreshFilters(); }, []);

    const load = useCallback(() => {
        setErr("");
        A.searchMachines(q).then((r) => { setRows(r.rows); setTotal(r.total); }).catch((e) => setErr(e.message));
    }, [q]);
    useEffect(() => { if (tab === "machines") { const t = setTimeout(load, 250); return () => clearTimeout(t); } }, [tab, load]);

    const done = (r: { changed: number; skipped: number }) => { setMsg(`${r.changed} changed, ${r.skipped} already had that owner.`); setSel(new Set()); load(); refreshFilters(); };
    const set = (patch: Partial<A.SearchBody>) => { setQ({ ...q, page: 1, ...patch }); setSel(new Set()); };
    const toggle = (m: string) => setSel((s) => { const n = new Set(s); n.has(m) ? n.delete(m) : n.add(m); return n; });
    const pages = Math.max(1, Math.ceil(total / q.size));

    return (
        <div className="pt own">
            <div className="pt-tabs" role="tablist">
                {(["machines", "conflicts", "unassigned", "tools"] as Tab[]).map((t) => (
                    <button key={t} role="tab" aria-selected={tab === t} onClick={() => { setTab(t); setMsg(""); setErr(""); }}>
                        {{ machines: "Machines", conflicts: "Conflicts", unassigned: "Unassigned", tools: "Transfer & import" }[t]}</button>))}
            </div>
            {err && <div className="pt-err" role="alert">{err}</div>}
            {msg && <div className="pt-note">{msg}</div>}

            {tab === "machines" && <>
                <div className="pt-bar">
                    <label>Search machine or dealer<input value={q.search} onChange={(e) => set({ search: e.target.value })} /></label>
                    <label>State<select value={q.state} onChange={(e) => set({ state: e.target.value })}><option value="">All</option>{flt.states.map((s) => <option key={s}>{s}</option>)}</select></label>
                    <label>Owner<select value={q.owner} onChange={(e) => set({ owner: e.target.value })}><option value="">All</option>{flt.engineers.map((e) => <option key={e.eng_code} value={e.eng_code}>{e.eng_name} ({e.eng_code})</option>)}</select></label>
                    <label>Status<select value={q.status} onChange={(e) => set({ status: e.target.value })}><option value="">All</option><option>Active</option><option>Deactive</option></select></label>
                    <button className="primary" disabled={!sel.size} onClick={() => setDlg({ count: sel.size, run: async (e, d, r) => done(await A.assign([...sel], e, d, r)) })}>Assign selected ({sel.size})</button>
                    <button disabled={!total} onClick={() => setDlg({ count: total, run: async (e, d, r) => done(await A.assignFiltered(q, e, d, r)) })}>Assign all {total.toLocaleString()} matching</button>
                </div>
                <div className="pt-wrap"><table>
                    <thead><tr><th><input type="checkbox" aria-label="Select page" checked={rows.length > 0 && rows.every((r) => sel.has(r.machine_no))}
                        onChange={(e) => setSel(e.target.checked ? new Set([...sel, ...rows.map((r) => r.machine_no)]) : new Set([...sel].filter((m) => !rows.some((r) => r.machine_no === m))))} /></th>
                        <th>Machine</th><th>Dealer</th><th>State</th><th>Center</th><th>Owner</th><th>Status</th><th>Changed</th><th></th></tr></thead>
                    <tbody>{rows.map((r) => (
                        <tr key={r.machine_no}>
                            <td><input type="checkbox" aria-label={`Select ${r.machine_no}`} checked={sel.has(r.machine_no)} onChange={() => toggle(r.machine_no)} /></td>
                            <td>{r.machine_no}</td><td>{r.dealer_name}</td><td>{r.state}</td><td>{r.center}</td>
                            <td>{r.eng_name} ({r.eng_code})</td><td>{r.mc_status}</td>
                            <td>{r.source === "manual" ? `${r.updated_by}` : "import"}</td>
                            <td><button onClick={async () => setHist({ m: r.machine_no, rows: await A.machineHistory(r.machine_no) })}>History</button></td>
                        </tr>))}
                        {!rows.length && <tr><td colSpan={9}>No machines match.</td></tr>}</tbody>
                </table></div>
                <div className="pt-pager">
                    <button disabled={q.page <= 1} onClick={() => setQ({ ...q, page: q.page - 1 })}>Prev</button>
                    <span>Page {q.page} of {pages} ({total.toLocaleString()} machines)</span>
                    <button disabled={q.page >= pages} onClick={() => setQ({ ...q, page: q.page + 1 })}>Next</button>
                </div>
            </>}

            {tab === "conflicts" && <Conflicts onError={setErr} onDone={() => { setMsg("Owner saved."); refreshFilters(); }} />}
            {tab === "unassigned" && <Unassigned engineers={flt.engineers} onError={setErr} onDone={done} />}
            {tab === "tools" && <Tools engineers={flt.engineers} onError={setErr} onMsg={setMsg} onDone={() => refreshFilters()} />}

            {dlg && <AssignDialog count={dlg.count} engineers={flt.engineers} onClose={() => setDlg(null)} onSubmit={dlg.run} />}
            {hist && <div className="pt-modal" role="dialog" aria-modal="true"><div>
                <strong>History of {hist.m}</strong>
                {hist.rows.map((h, i) => <div key={i}>{h.valid_from} to {h.valid_to ?? "now"}: {h.eng_name} ({h.eng_code}){h.reason ? `, ${h.reason}` : ""}{h.changed_by ? ` by ${h.changed_by}` : ""}</div>)}
                <div><button onClick={() => setHist(null)}>Close</button></div></div></div>}
        </div>
    );
}

function Conflicts({ onError, onDone }: { onError: (m: string) => void; onDone: () => void }) {
    const [page, setPage] = useState(1);
    const [d, setD] = useState<{ total: number; rows: A.ConflictRow[] }>({ total: 0, rows: [] });
    const load = useCallback(() => { A.listConflicts(page).then(setD).catch((e) => onError(e.message)); }, [page, onError]);
    useEffect(load, [load]);
    return <>
        <div className="pt-note">Machines listed under more than one owner in the dealer file. The system kept the Active, most recently installed one; pick another here if that is wrong.</div>
        <div className="pt-wrap"><table>
            <thead><tr><th>Machine</th><th>Candidate</th><th>Status</th><th>Currently kept</th><th></th></tr></thead>
            <tbody>{d.rows.map((c) => (
                <tr key={c.machine_no + c.eng_code}><td>{c.machine_no}</td><td>{c.eng_name} ({c.eng_code})</td><td>{c.mc_status}</td><td>{c.chosen_eng_code}</td>
                    <td><button onClick={async () => { try { await A.resolveConflict(c.machine_no, c.eng_code, today()); onDone(); load(); } catch (e: any) { onError(e.message); } }}>Keep this owner</button></td></tr>))}
                {!d.rows.length && <tr><td colSpan={5}>No conflicts.</td></tr>}</tbody></table></div>
        <div className="pt-pager"><button disabled={page <= 1} onClick={() => setPage(page - 1)}>Prev</button><span>Page {page} ({d.total} total)</span>
            <button disabled={page * 50 >= d.total} onClick={() => setPage(page + 1)}>Next</button></div>
    </>;
}

function Unassigned({ engineers, onError, onDone }: { engineers: A.Engineer[]; onError: (m: string) => void; onDone: (r: { changed: number; skipped: number }) => void }) {
    const now = new Date();
    const [year, setYear] = useState(now.getFullYear()); const [month, setMonth] = useState(now.getMonth() + 1);
    const [list, setList] = useState<string[] | null>(null); const [dlg, setDlg] = useState(false);
    const check = () => A.listUnassigned(year, month).then((r) => setList(r.machines)).catch((e) => onError(e.message));
    return <>
        <div className="pt-note">Machines that had service calls in the chosen month but have no owner, so their calls cannot count for short-staff.</div>
        <div className="pt-bar">
            <label>Month<input type="number" min={1} max={12} value={month} onChange={(e) => setMonth(+e.target.value)} style={{ width: 70 }} /></label>
            <label>Year<input type="number" value={year} onChange={(e) => setYear(+e.target.value)} style={{ width: 90 }} /></label>
            <button className="primary" onClick={check}>Find</button>
            <button disabled={!list?.length} onClick={() => setDlg(true)}>Assign all {list?.length ?? 0} to…</button>
        </div>
        {list && <div className="pt-wrap" style={{ maxHeight: 360 }}><table><tbody>{list.map((m) => <tr key={m}><td>{m}</td></tr>)}{!list.length && <tr><td>None. Every machine has an owner.</td></tr>}</tbody></table></div>}
        {dlg && list && <AssignDialog count={list.length} engineers={engineers} onClose={() => setDlg(false)}
            onSubmit={async (e, d, r) => { const res = await A.assign(list, e, d, r); onDone(res); setList(null); }} />}
    </>;
}

function Tools({ engineers, onError, onMsg, onDone }: { engineers: A.Engineer[]; onError: (m: string) => void; onMsg: (m: string) => void; onDone: () => void }) {
    const [from, setFrom] = useState(""); const [to, setTo] = useState(""); const [date, setDate] = useState(today());
    const [reason, setReason] = useState(""); const [count, setCount] = useState<number | null>(null);
    const run = (p: Promise<any>, fmt: (r: any) => string) => p.then((r) => { onMsg(fmt(r)); onDone(); }).catch((e) => onError(e.message));
    return <div style={{ display: "grid", gap: 24, maxWidth: 560 }}>
        <section><h3>Transfer all machines from one engineer to another</h3>
            <div className="pt-bar">
                <label>From<select value={from} onChange={(e) => { setFrom(e.target.value); setCount(null); if (e.target.value) A.transferPreview(e.target.value).then((r) => setCount(r.machines)); }}><option value="">Choose</option>{engineers.map((e) => <option key={e.eng_code} value={e.eng_code}>{e.eng_name} ({e.eng_code})</option>)}</select></label>
                <label>To<select value={to} onChange={(e) => setTo(e.target.value)}><option value="">Choose</option>{engineers.map((e) => <option key={e.eng_code} value={e.eng_code}>{e.eng_name} ({e.eng_code})</option>)}</select></label>
                <label>Effective from<input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
                <label>Reason<input value={reason} onChange={(e) => setReason(e.target.value)} /></label>
            </div>
            <button className="primary" disabled={!from || !to || !count}
                onClick={() => confirm(`Move ${count} machine(s) from ${from} to ${to} effective ${date}?`) && run(A.transfer(from, to, date, reason), (r) => `${r.changed} machine(s) moved.`)}>
                Transfer{count != null ? ` ${count} machine(s)` : ""}</button>
        </section>
        <section><h3>Reassign from a file</h3>
            <div className="pt-note">Excel or CSV with columns Machine No, Eng Code and optional Effective Date (blank = the date below).</div>
            <div className="pt-bar"><label>Default effective date<input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
                <label>File<input type="file" accept=".xlsx,.csv" onChange={(e) => { const f = e.target.files?.[0]; if (f) run(A.importReassign(f, date), (r) => `${r.rows} rows read: ${r.changed} changed, ${r.skipped} unchanged.`); e.target.value = ""; }} /></label></div>
        </section>
        <section><h3>First-time load from the dealer file</h3>
            <div className="pt-note">Sheet "Dealer Data". Only works while ownership is empty (otherwise it refuses). Takes about a minute for 100k rows.</div>
            <input type="file" accept=".xlsx" onChange={(e) => { const f = e.target.files?.[0]; if (f) run(A.seedFromDealerFile(f, false), (r) => `Loaded ${r.machines} machines, ${r.conflicts} conflict rows to review.`); e.target.value = ""; }} />
        </section>
    </div>;
}