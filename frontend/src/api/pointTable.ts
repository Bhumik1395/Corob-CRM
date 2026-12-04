import { api, upload } from "./http";

export interface PointRow {
    emp_code: string; name: string; state: string;
    calls: number; undernorm: number; first_visit: number; thd_total: number; thd_online: number;
    pm_done: number; repeated: number; short_staff: number; install_open: number | null;
    no_calls: boolean; install_missing: boolean;
    eff_pm_pct: number; dealer_rating: number; rapl: number; remark: string;
    closing_pct: number; closing_pts: number; install_pts: number;
    first_visit_pct: number; first_visit_pts: number; thd_pct: number; thd_pts: number; w1: number;
    pm_pct: number; pm_pts: number; eff_pm_pts: number; repeated_pts: number; w2: number;
    dealer_pts: number; w3: number; rapl_pts: number; beyond_pct: number; beyond_pts: number; w4: number;
    total: number;
}
export interface PointTableResponse {
    year: number; month: number; state: string; rows: PointRow[];
    diagnostics: { calls_on_unowned_machines: number; engineers: number };
}
export interface ManualEdit {
    eng_code: string; year: number; month: number;
    dealer_rating?: number; rapl?: number; effective_pm_pct?: number; installation_open?: number; remark?: string;
    clear?: string[];
}

export const pointTableFilters = () => api<{ states: string[]; latest: { year: number; month: number } }>("/api/point-table/filters");
export const loadPointTable = (year: number, month: number, state: string) =>
    api<PointTableResponse>("/api/point-table", { year, month, state });
export const saveManual = (e: ManualEdit) => api<{ ok: boolean }>("/api/point-table/manual", e);
export const uploadOpenInstallation = (file: File, asOf: string) => {
    const f = new FormData();
    f.append("file", file);
    f.append("as_of", asOf);
    return upload<{ rows: number; as_of: string }>("/api/point-table/open-installation", f);
};