import { useEffect, useState } from "react";
import { Save, UserPlus, Power } from "lucide-react";
import { apiFetch, type StaffInfo, type StoreInfo } from "../api/client";

interface Props {
    mode: "store" | "staff";
    store: StoreInfo;
    onStoreUpdated: (s: StoreInfo) => void;
}

export default function OwnerSettings({ mode, store, onStoreUpdated }: Props) {
    // Store profile state
    const [form, setForm] = useState(store);
    const [msg, setMsg] = useState("");

    // Staff state
    const [staffList, setStaffList] = useState<StaffInfo[]>([]);
    const [staffCode, setStaffCode] = useState("");
    const [staffName, setStaffName] = useState("");
    const [staffPhone, setStaffPhone] = useState("");
    const [staffRole, setStaffRole] = useState<"BILLER" | "PACKER" | "RIDER" | "MANAGER">("BILLER");
    const [staffPin, setStaffPin] = useState("");

    useEffect(() => {
        setForm(store);
        if (mode === "staff") loadStaff();
    }, [mode, store]);

    async function loadStaff() {
        try {
            setStaffList(await apiFetch<StaffInfo[]>("/api/accounts/staff/"));
        } catch { }
    }

    async function saveStore(e: React.FormEvent) {
        e.preventDefault();
        setMsg("");
        try {
            const updated = await apiFetch<StoreInfo>("/api/tenants/my-store/", {
                method: "PATCH",
                body: JSON.stringify(form),
            });
            onStoreUpdated(updated);
            setMsg("Store details updated!");
        } catch (err: any) {
            setMsg(err.message);
        }
    }

    async function addStaff(e: React.FormEvent) {
        e.preventDefault();
        setMsg("");
        try {
            await apiFetch("/api/accounts/staff/", {
                method: "POST",
                body: JSON.stringify({
                    staff_code: staffCode,
                    name: staffName,
                    phone: staffPhone,
                    role: staffRole,
                    pin: staffPin,
                }),
            });
            setStaffCode(""); setStaffName(""); setStaffPhone(""); setStaffPin("");
            setMsg("Staff member added!");
            loadStaff();
        } catch (err: any) {
            setMsg(err.message);
        }
    }

    async function toggleStaff(member: StaffInfo) {
        await apiFetch(`/api/accounts/staff/${member.id}/`, {
            method: "PATCH",
            body: JSON.stringify({ is_active: !member.is_active }),
        });
        loadStaff();
    }

    if (mode === "store") {
        return (
            <form onSubmit={saveStore} className="bg-white rounded-2xl p-4 border border-slate-200 space-y-3 pb-6 mb-24">
                <h2 className="font-bold text-lg text-slate-900">My Store Details</h2>
                {msg && <div className="p-2.5 rounded-xl bg-emerald-50 text-emerald-800 text-sm font-medium">{msg}</div>}

                <div>
                    <label className="text-xs font-bold text-slate-500">Store Name</label>
                    <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="w-full px-3 py-2.5 rounded-xl border border-slate-300" />
                </div>
                <div>
                    <label className="text-xs font-bold text-slate-500">Tagline (shown on login & bills)</label>
                    <input value={form.tagline} onChange={(e) => setForm({ ...form, tagline: e.target.value })} className="w-full px-3 py-2.5 rounded-xl border border-slate-300" />
                </div>
                <div className="grid grid-cols-2 gap-2">
                    <div>
                        <label className="text-xs font-bold text-slate-500">Phone</label>
                        <input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} className="w-full px-3 py-2.5 rounded-xl border border-slate-300" />
                    </div>
                    <div>
                        <label className="text-xs font-bold text-slate-500">UPI ID (VPA)</label>
                        <input value={form.upi_vpa} onChange={(e) => setForm({ ...form, upi_vpa: e.target.value })} placeholder="store@upi" className="w-full px-3 py-2.5 rounded-xl border border-slate-300" />
                    </div>
                </div>
                <div>
                    <label className="text-xs font-bold text-slate-500">Address</label>
                    <textarea value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} rows={2} className="w-full px-3 py-2.5 rounded-xl border border-slate-300" />
                </div>
                <div>
                    <label className="text-xs font-bold text-slate-500">11:00 PM Daily Report Email</label>
                    <input type="email" value={form.digest_email} onChange={(e) => setForm({ ...form, digest_email: e.target.value })} placeholder="owner@gmail.com" className="w-full px-3 py-2.5 rounded-xl border border-slate-300" />
                </div>

                <label className="flex items-center justify-between p-3 rounded-xl bg-slate-50 border border-slate-200 text-sm font-semibold">
                    <span>Enable GST Billing (Optional)</span>
                    <input
                        type="checkbox"
                        checked={Boolean(form.flags?.enable_gst)}
                        onChange={(e) => setForm({ ...form, flags: { ...form.flags, enable_gst: e.target.checked } })}
                        className="w-5 h-5"
                    />
                </label>

                <button type="submit" className="w-full py-3.5 rounded-xl bg-teal-700 text-white font-bold flex items-center justify-center gap-2">
                    <Save size={18} /> Save Store Profile
                </button>
            </form>
        );
    }

    return (
        <div className="space-y-4 pb-24">
            <div className="bg-white rounded-2xl p-4 border border-slate-200 space-y-3">
                <div className="flex items-center justify-between">
                    <h2 className="font-bold text-lg text-slate-900">Add Staff ID</h2>
                    <span className="text-[11px] text-slate-500 font-semibold">
                        Limits: {store.limits.max_billers}B · {store.limits.max_packers}P · {store.limits.max_riders}R
                    </span>
                </div>
                {msg && <div className="p-2.5 rounded-xl bg-sky-50 text-sky-800 text-sm font-medium">{msg}</div>}

                <form onSubmit={addStaff} className="space-y-2.5">
                    <div className="grid grid-cols-2 gap-2">
                        <input value={staffCode} onChange={(e) => setStaffCode(e.target.value.toUpperCase())} placeholder="Staff ID (B1, P1)" className="px-3 py-2.5 rounded-xl border border-slate-300 uppercase" required />
                        <select value={staffRole} onChange={(e) => setStaffRole(e.target.value as any)} className="px-3 py-2.5 rounded-xl border border-slate-300 bg-white">
                            <option value="BILLER">Biller</option>
                            <option value="PACKER">Packer</option>
                            <option value="RIDER">Delivery Rider</option>
                            <option value="MANAGER">Manager</option>
                        </select>
                    </div>
                    <input value={staffName} onChange={(e) => setStaffName(e.target.value)} placeholder="Staff Full Name" className="w-full px-3 py-2.5 rounded-xl border border-slate-300" required />
                    <div className="grid grid-cols-2 gap-2">
                        <input value={staffPhone} onChange={(e) => setStaffPhone(e.target.value)} placeholder="Phone" className="px-3 py-2.5 rounded-xl border border-slate-300" />
                        <input value={staffPin} onChange={(e) => setStaffPin(e.target.value)} placeholder="4-digit PIN" maxLength={6} inputMode="numeric" className="px-3 py-2.5 rounded-xl border border-slate-300" required />
                    </div>
                    <button type="submit" className="w-full py-3 rounded-xl bg-slate-900 text-white font-bold flex items-center justify-center gap-2">
                        <UserPlus size={18} /> Create Staff Login
                    </button>
                </form>
            </div>

            <div className="space-y-2">
                {staffList.map((m) => (
                    <div key={m.id} className="bg-white p-3 rounded-xl border border-slate-200 flex items-center justify-between">
                        <div>
                            <div className="font-bold text-sm text-slate-900">
                                {m.name} <span className="text-teal-700">({m.staff_code})</span>
                            </div>
                            <div className="text-xs text-slate-500">
                                {m.role} • {m.is_active ? "Active" : "Disabled"}
                            </div>
                        </div>
                        {m.role !== "OWNER" && (
                            <button
                                onClick={() => toggleStaff(m)}
                                className={`p-2 rounded-xl text-xs font-bold flex items-center gap-1 ${m.is_active ? "bg-red-50 text-red-700" : "bg-emerald-50 text-emerald-700"
                                    }`}
                            >
                                <Power size={14} /> {m.is_active ? "Disable" : "Enable"}
                            </button>
                        )}
                    </div>
                ))}
            </div>
        </div>
    );
}