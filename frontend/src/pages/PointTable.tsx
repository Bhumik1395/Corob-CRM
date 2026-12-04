import { useCallback, useEffect, useMemo, useState } from "react";
import { loadPointTable, pointTableFilters, saveManual, uploadOpenInstallation, type PointRow, type PointTableResponse } from "../api/pointTable";
import "./pt.css";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const f1 = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

type Col = { label: string; key: keyof PointRow; derived?: boolean; tip?: (r: PointRow) => string };
const COLS: Col[] = [
    { label: "Emp Code", key: "emp_code" },
    { label: "Name", key: "name" },
    { label: "Call closing within Norm", key: "closing_pts", tip: (r) => `${r.undernorm}/${r.calls} = ${f1(r.closing_pct)}%` },
    { label: "Installation calls open", key: "install_pts", tip: (r) => (r.install_missing ? "no Open Installation snapshot" : `${r.install_open} open`) },
    { label: "First Visit Resolved", key: "first_visit_pts", tip: (r) => `${r.first_visit}/${r.calls} = ${f1(r.first_visit_pct)}%` },
    { label: "THD%", key: "thd_pts", tip: (r) => `${r.thd_online}/${r.thd_total} = ${f1(r.thd_pct)}%` },
    { label: "Weightage (50%)", key: "w1", derived: true },
    { label: "PM Target", key: "pm_pts", tip: (r) => `${r.pm_done}/20 = ${f1(r.pm_pct)}%` },
    { label: "Effective PM%", key: "eff_pm_pts" },
    { label: "Repeated complaints per M/C", key: "repeated_pts", tip: (r) => `${r.repeated} repeated call(s)` },
    { label: "Weightage (40%)", key: "w2", derived: true },
    { label: "Dealer Rating", key: "dealer_rating" },
    { label: "Weightage (20%, not in total)", key: "w3", derived: true },
    { label: "Learning & skill", key: "rapl" },
    { label: "Work beyond duties", key: "beyond_pts", tip: (r) => `${r.short_staff}/20 = ${f1(r.beyond_pct)}%` },
    { label: "Weightage (10%)", key: "w4", derived: true },
    { label: "TOTAL", key: "total", derived: true },
    { label: "Remark", key: "remark" },
];

export default function PointTable() {
    const now = new Date();
    const [year, setYear] = useState(now.getFullYear());
    const [month, setMonth] = useState(now.getMonth() + 1);
    const [state, setState] = useState("");
    const [states, setStates] = useState<string[]>([]);
    const [data, setData] = useState<PointTableResponse | null>(null);
    const [err, setErr] = useState("");
    const [busy, setBusy] = useState(false);
    const [sort, setSort] = useState<{ key: keyof PointRow; dir: 1 | -1 } | null>(null);
    const [ready, setReady] = useState(false);

    useEffect(() => {
        pointTableFilters().then((f) => { setStates(f.states); setYear(f.latest.year); setMonth(f.latest.month); })
            .catch((e) => setErr(e.message)).finally(() => setReady(true));
    }, []);

    const load = useCallback(() => {
        setBusy(true); setErr("");
        loadPointTable(year, month, state).then(setData).catch((e) => setErr(e.message)).finally(() => setBusy(false));
    }, [year, month, state]);
    useEffect(() => { if (ready) load(); }, [ready, load]);

    const rows = useMemo(() => {
        const r = [...(data?.rows ?? [])];
        const s = sort;
        if (s) r.sort((a, b) => {
            const x: any = a[s.key] ?? -1, y: any = b[s.key] ?? -1;
            return (x > y ? 1 : x < y ? -1 : 0) * s.dir;
        });
        return r;
    }, [data, sort]);

    const save = async (r: PointRow, field: "dealer_rating" | "rapl" | "effective_pm_pct" | "remark", raw: string) => {
        const current = field === "effective_pm_pct" ? r.eff_pm_pct : (r as any)[field];
        if (String(current) === raw) return;
        try {
            await saveManual({ eng_code: r.emp_code, year, month, [field]: field === "remark" ? raw : Number(raw) });
            load();
        } catch (e: any) { setErr(e.message); }
    };

    const onUpload = async (file: File | undefined) => {
        if (!file) return;
        const asOf = prompt("Open Installation list is as of which date? (YYYY-MM-DD)", new Date().toISOString().slice(0, 10));
        if (!asOf) return;
        try { await uploadOpenInstallation(file, asOf); load(); } catch (e: any) { setErr(e.message); }
    };

    const cell = (r: PointRow, c: Col) => {
        const v = r[c.key];
        if (c.key === "name") return <>{v}{r.no_calls && <span className="pt-badge">No calls</span>}</>;
        if (c.key === "install_pts") return <>{v}{r.install_missing && <span className="pt-badge">n/a</span>}</>;
        const num = (field: any, val: number, w = "cell") => (
            <input className={w} type="number" min={0} max={100} defaultValue={val} key={`${r.emp_code}-${field}-${val}`}
                onBlur={(e) => save(r, field, e.target.value)} />);
        if (c.key === "dealer_rating") return num("dealer_rating", r.dealer_rating);
        if (c.key === "rapl") return num("rapl", r.rapl);
        if (c.key === "eff_pm_pts") return <>{v} {num("effective_pm_pct", r.eff_pm_pct)}%</>;
        if (c.key === "remark") return <input className="remark" defaultValue={r.remark} key={`${r.emp_code}-rm-${r.remark}`} onBlur={(e) => save(r, "remark", e.target.value)} />;
        return typeof v === "number" ? f1(v) : String(v);
    };

    return (
        <div className="pt">
            <div className="pt-bar">
                <label>Month<select value={month} onChange={(e) => setMonth(+e.target.value)}>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</select></label>
                <label>Year<input type="number" value={year} onChange={(e) => setYear(+e.target.value)} style={{ width: 90 }} /></label>
                <label>State<select value={state} onChange={(e) => setState(e.target.value)}><option value="">All</option>{states.map((s) => <option key={s}>{s}</option>)}</select></label>
                <label>Open Installation list<input type="file" accept=".xlsx" onChange={(e) => onUpload(e.target.files?.[0])} /></label>
            </div>
            {err && <div className="pt-err" role="alert">{err}</div>}
            {busy && <div className="pt-note">Loading…</div>}
            <div className="pt-wrap">
                <table>
                    <thead><tr>{COLS.map((c) => (
                        <th key={c.label} onClick={() => setSort((s) => ({ key: c.key, dir: s?.key === c.key && s.dir === 1 ? -1 : 1 }))}>
                            {c.label}{sort?.key === c.key ? (sort.dir === 1 ? " ▲" : " ▼") : ""}
                        </th>))}</tr></thead>
                    <tbody>
                        {rows.map((r) => (
                            <tr key={r.emp_code}>{COLS.map((c) => (
                                <td key={c.label} className={`${c.key === "total" ? "total" : ""} ${c.derived ? "derived" : ""}`} title={c.tip?.(r)}>{cell(r, c)}</td>))}</tr>))}
                        {!rows.length && !busy && <tr><td colSpan={COLS.length}>No engineers with service or PM activity in this month.</td></tr>}
                    </tbody>
                </table>
            </div>
            {data && data.diagnostics.calls_on_unowned_machines > 0 &&
                <div className="pt-note">{data.diagnostics.calls_on_unowned_machines} call(s) were on machines with no owner and are not in short-staff. Fix them on the Machine Ownership page.</div>}
            <div className="pt-note">Dealer rating, Learning &amp; skill, Effective PM% and Remark are editable (defaults 50, 0, 100%). Hover a score to see the numbers behind it.</div>
        </div>
    );
}