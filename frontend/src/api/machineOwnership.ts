import { api, upload } from "./http";

export interface MachineRow {
    machine_no: string; eng_code: string; eng_name: string; dealer_name: string; state: string;
    center: string; mc_status: string; source: string; updated_by: string; updated_at: string | null;
}
export interface SearchBody { search: string; state: string; owner: string; status: string; page: number; size: number }
export interface Engineer { eng_code: string; eng_name: string }
export interface HistoryRow { eng_code: string; eng_name: string; valid_from: string; valid_to: string | null; changed_by: string; reason: string }
export interface ConflictRow { machine_no: string; eng_code: string; eng_name: string; mc_status: string; chosen_eng_code: string }

const P = "/api/machine-ownership";
export const ownershipFilters = () => api<{ states: string[]; engineers: Engineer[] }>(`${P}/filters`);
export const searchMachines = (b: SearchBody) => api<{ total: number; rows: MachineRow[] }>(`${P}/search`, b);
export const assign = (machine_nos: string[], eng_code: string, effective_from: string, reason: string) =>
    api<{ changed: number; skipped: number }>(`${P}/assign`, { machine_nos, eng_code, effective_from, reason }, "PUT");
export const assignFiltered = (filter: SearchBody, eng_code: string, effective_from: string, reason: string) =>
    api<{ changed: number; skipped: number }>(`${P}/bulk`, { filter, eng_code, effective_from, reason });
export const transferPreview = (from_eng: string) => api<{ machines: number }>(`${P}/transfer`, { from_eng, to_eng: "", preview_only: true });
export const transfer = (from_eng: string, to_eng: string, effective_from: string, reason: string) =>
    api<{ changed: number; skipped: number }>(`${P}/transfer`, { from_eng, to_eng, effective_from, reason });
export const machineHistory = (machine_no: string) => api<HistoryRow[]>(`${P}/history`, { machine_no });
export const listConflicts = (page: number, size = 50) => api<{ total: number; rows: ConflictRow[] }>(`${P}/conflicts`, { page, size });
export const resolveConflict = (machine_no: string, eng_code: string, effective_from: string) =>
    api<{ changed: number }>(`${P}/conflicts/resolve`, { machine_no, eng_code, effective_from });
export const listUnassigned = (year: number, month: number) => api<{ machines: string[] }>(`${P}/unassigned`, { year, month });
export const importReassign = (file: File, effective_from: string) => {
    const f = new FormData();
    f.append("file", file); f.append("mode", "reassign"); f.append("effective_from", effective_from);
    return upload<{ changed: number; skipped: number; rows: number }>(`${P}/import`, f);
};
export const seedFromDealerFile = (file: File, replace: boolean) => {
    const f = new FormData();
    f.append("file", file); f.append("mode", "seed"); f.append("replace", String(replace));
    return upload<Record<string, number>>(`${P}/import`, f);
};