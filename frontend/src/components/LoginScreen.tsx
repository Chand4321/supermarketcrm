import { useState } from "react";
import { Store, Lock, ArrowRight, CheckCircle2 } from "lucide-react";
import { apiFetch, saveSession, type SessionData } from "../api/client";

interface Props {
    onLoggedIn: (session: SessionData) => void;
}

export default function LoginScreen({ onLoggedIn }: Props) {
    const [storeCode, setStoreCode] = useState(localStorage.getItem("last_store_code") || "");
    const [storeBrand, setStoreBrand] = useState<{ name: string; tagline: string } | null>(null);
    const [staffCode, setStaffCode] = useState("OWNER");
    const [pin, setPin] = useState("");
    const [error, setError] = useState("");
    const [loading, setLoading] = useState(false);

    async function lookupStore(e: React.FormEvent) {
        e.preventDefault();
        setError("");
        setLoading(true);
        try {
            const code = storeCode.trim().toLowerCase();
            const data = await apiFetch<{ name: string; tagline: string; store_code: string }>(
                `/api/tenants/public/${code}/`
            );
            setStoreBrand({ name: data.name, tagline: data.tagline });
            setStoreCode(data.store_code);
            localStorage.setItem("last_store_code", data.store_code);
        } catch (err: any) {
            setError(err.message || "Store not found");
        } finally {
            setLoading(false);
        }
    }

    async function handleLogin(e: React.FormEvent) {
        e.preventDefault();
        setError("");
        setLoading(true);
        try {
            const data = await apiFetch<SessionData>("/api/auth/login/", {
                method: "POST",
                body: JSON.stringify({
                    store_code: storeCode,
                    staff_code: staffCode,
                    pin,
                }),
            });
            saveSession(data);
            onLoggedIn(data);
        } catch (err: any) {
            setError(err.message || "Login failed");
        } finally {
            setLoading(false);
        }
    }

    return (
        <div className="min-h-screen flex items-center justify-center p-4 bg-gradient-to-b from-teal-700 to-teal-900">
            <div className="w-full max-w-sm bg-white rounded-2xl shadow-xl p-6 space-y-5">
                <div className="text-center space-y-1">
                    <div className="w-14 h-14 mx-auto rounded-2xl bg-teal-100 text-teal-700 flex items-center justify-center">
                        <Store size={30} />
                    </div>
                    <h1 className="text-xl font-bold text-slate-900">
                        {storeBrand ? storeBrand.name : "Connect Your Store"}
                    </h1>
                    <p className="text-sm text-slate-500">
                        {storeBrand ? storeBrand.tagline : "Enter your unique Store Code to continue"}
                    </p>
                </div>

                {error && (
                    <div className="p-3 rounded-xl bg-red-50 text-red-700 text-sm font-medium border border-red-200">
                        {error}
                    </div>
                )}

                {!storeBrand ? (
                    <form onSubmit={lookupStore} className="space-y-4">
                        <div>
                            <label className="block text-sm font-semibold text-slate-700 mb-1">Store Code</label>
                            <input
                                type="text"
                                value={storeCode}
                                onChange={(e) => setStoreCode(e.target.value)}
                                placeholder="e.g. shree-ram-mart"
                                className="w-full px-4 py-3 text-lg rounded-xl border border-slate-300 focus:border-teal-600 focus:outline-none"
                                required
                            />
                        </div>
                        <button
                            type="submit"
                            disabled={loading}
                            className="w-full py-3.5 rounded-xl bg-teal-700 text-white font-bold text-base flex items-center justify-center gap-2 active:scale-98"
                        >
                            {loading ? "Finding Store..." : "Continue"} <ArrowRight size={18} />
                        </button>
                    </form>
                ) : (
                    <form onSubmit={handleLogin} className="space-y-4">
                        <div className="flex items-center justify-between px-3 py-2 bg-teal-50 rounded-xl text-xs text-teal-800">
                            <span className="flex items-center gap-1.5 font-semibold">
                                <CheckCircle2 size={15} /> {storeCode}
                            </span>
                            <button
                                type="button"
                                onClick={() => setStoreBrand(null)}
                                className="underline font-medium"
                            >
                                Switch Store
                            </button>
                        </div>

                        <div>
                            <label className="block text-sm font-semibold text-slate-700 mb-1">Staff ID</label>
                            <input
                                type="text"
                                value={staffCode}
                                onChange={(e) => setStaffCode(e.target.value.toUpperCase())}
                                placeholder="OWNER, B1, P1"
                                className="w-full px-4 py-3 text-lg rounded-xl border border-slate-300 uppercase"
                                required
                            />
                        </div>

                        <div>
                            <label className="block text-sm font-semibold text-slate-700 mb-1">4-Digit PIN</label>
                            <input
                                type="password"
                                inputMode="numeric"
                                maxLength={6}
                                value={pin}
                                onChange={(e) => setPin(e.target.value)}
                                placeholder="••••"
                                className="w-full px-4 py-3 text-2xl tracking-widest rounded-xl border border-slate-300 text-center"
                                required
                            />
                        </div>

                        <button
                            type="submit"
                            disabled={loading}
                            className="w-full py-3.5 rounded-xl bg-teal-700 text-white font-bold text-base flex items-center justify-center gap-2"
                        >
                            <Lock size={18} /> {loading ? "Signing in..." : "Open My Store"}
                        </button>
                    </form>
                )}
            </div>
        </div>
    );
}