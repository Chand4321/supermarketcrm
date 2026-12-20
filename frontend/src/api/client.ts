export interface StoreInfo {
    id: string;
    name: string;
    store_code: string;
    tagline: string;
    phone: string;
    address: string;
    gstin: string;
    upi_vpa: string;
    upi_payee_name: string;
    digest_email: string;
    flags: Record<string, boolean>;
    limits: { max_billers: number; max_packers: number; max_riders: number };
}

export interface StaffInfo {
    id: string;
    staff_code: string;
    name: string;
    phone: string;
    role: "OWNER" | "MANAGER" | "BILLER" | "PACKER" | "RIDER";
    is_active: boolean;
}

export interface SessionData {
    access: string;
    refresh: string;
    store: StoreInfo;
    staff: StaffInfo;
}

const SESSION_KEY = "kirana_session_v1";

export function getSession(): SessionData | null {
    const raw = localStorage.getItem(SESSION_KEY);
    return raw ? JSON.parse(raw) : null;
}

export function saveSession(data: SessionData) {
    localStorage.setItem(SESSION_KEY, JSON.stringify(data));
}

export function clearSession() {
    localStorage.removeItem(SESSION_KEY);
}

export async function apiFetch<T = any>(path: string, options: RequestInit = {}): Promise<T> {
    const session = getSession();
    const headers: Record<string, string> = {
        "Content-Type": "application/json",
        ...(options.headers as Record<string, string>),
    };
    if (session?.access) {
        headers["Authorization"] = `Bearer ${session.access}`;
    }

    const res = await fetch(path, { ...options, headers });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
        throw new Error(data.detail || `Request failed (${res.status})`);
    }
    return data;
}