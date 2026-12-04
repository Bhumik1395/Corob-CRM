const BASE: string = (import.meta as any).env?.VITE_API_BASE ?? "";

function authHeaders(): Record<string, string> {
    const token = localStorage.getItem("corob_token");
    return token ? { Authorization: `Bearer ${token}` } : {};
}

async function handle<T>(res: Response): Promise<T> {
    if (res.ok) return res.json() as Promise<T>;
    let msg = `${res.status} ${res.statusText}`;
    try {
        const j = await res.json();
        if (j?.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {  }
    throw new Error(msg);
}

export function api<T>(path: string, body: unknown = {}, method: "POST" | "PUT" = "POST"): Promise<T> {
    return fetch(BASE + path, {
        method,
        headers: { "Content-Type": "application/json", ...authHeaders() },
        credentials: "include",
        body: JSON.stringify(body),
    }).then((r) => handle<T>(r));
}

export function upload<T>(path: string, form: FormData): Promise<T> {
    return fetch(BASE + path, { method: "POST", headers: authHeaders(), credentials: "include", body: form }).then((r) => handle<T>(r));
}