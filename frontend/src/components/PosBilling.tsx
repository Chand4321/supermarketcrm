import { useEffect, useRef, useState } from "react";
import { Printer, Truck, RotateCcw, PauseCircle, Plus, CheckCircle2, AlertTriangle } from "lucide-react";
import { apiFetch } from "../api/client";
import { buildEscPosReceipt } from "../utils/escpos";

const POUCH_CODES = ["MSD", "MGD", "CND", "RCB1", "BSN", "MYD"] as const;

interface CartLine {
    key: string;
    item_name: string;
    raw_code?: string;
    price_slab_id?: string;
    is_manual_item?: boolean;
    qty: number;
    unit: string;
    unit_price: number;
    line_total: number;
}

interface DisambigCandidate {
    slab_id: string;
    base_code: string;
    label: string;
    slab_price: string;
    line_total: string;
}

export default function PosBilling({
    counterName,
    role,
    storeName,
}: {
    counterName: string;
    role: string;
    storeName: string;
}) {
    const inputRef = useRef<HTMLInputElement | null>(null);
    const lastScanRef = useRef<{ code: string; at: number } | null>(null);

    const [codeInput, setCodeInput] = useState("");
    const [toast, setToast] = useState<string>("");
    const [cart, setCart] = useState<CartLine[]>([]);
    const [parked, setParked] = useState<Array<{ label: string; lines: CartLine[] }>>([]);
    const [pouchOpen, setPouchOpen] = useState(false);
    const [activePouch, setActivePouch] = useState<string>("MSD");

    // Disambiguation & mismatch fallback
    const [candidates, setCandidates] = useState<DisambigCandidate[]>([]);
    const [fallbackMode, setFallbackMode] = useState<"NONE" | "BASE_CODE" | "SLAB" | "QTY">("NONE");
    const [fbBase, setFbBase] = useState("KLM");
    const [fbSlab, setFbSlab] = useState("58");
    const [fbQty, setFbQty] = useState("1000G");

    // Manual item sheet
    const [manualOpen, setManualOpen] = useState(false);
    const [manualName, setManualName] = useState("");
    const [manualPrice, setManualPrice] = useState("");

    // Checkout & split tender
    const [cashPaid, setCashPaid] = useState("");
    const [upiPaid, setUpiPaid] = useState("");
    const [upiVerified, setUpiVerified] = useState(false);
    const [udharAdded, setUdharAdded] = useState("");
    const [bills, setBills] = useState<any[]>([]);
    const [relayJobs, setRelayJobs] = useState<any[]>([]);

    // Direct return & expense drawers
    const [retOpen, setRetOpen] = useState(false);
    const [retRef, setRetRef] = useState("");
    const [retTender, setRetTender] = useState<"CASH" | "UPI" | "KHATA_CREDIT">("CASH");
    const [retAmount, setRetAmount] = useState("");
    const [expLabel, setExpLabel] = useState("");
    const [expAmount, setExpAmount] = useState("");
    const [blindCash, setBlindCash] = useState("");

    const refocus = () => setTimeout(() => inputRef.current?.focus(), 20);

    const loadShared = async () => {
        const [b, r] = await Promise.all([
            apiFetch<any[]>("/api/pos/bills/"),
            apiFetch<any[]>("/api/pos/print-requests/?target_counter=Counter%20A"),
        ]);
        setBills(b);
        setRelayJobs(r);
    };

    useEffect(() => {
        void loadShared();
        refocus();
    }, []);

    // Keyboard 1 / 2 shortcuts for shared-slab disambiguation
    useEffect(() => {
        if (candidates.length < 2) return;
        const onKey = (e: KeyboardEvent) => {
            if (e.key === "1") pickCandidate(candidates[0]);
            if (e.key === "2" && candidates[1]) pickCandidate(candidates[1]);
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [candidates]);

    const addOrBumpLine = (line: Omit<CartLine, "key">) => {
        const now = Date.now();
        const sig = line.raw_code || line.item_name;
        if (lastScanRef.current && lastScanRef.current.code === sig && now - lastScanRef.current.at < 2000) {
            setCart((prev) =>
                prev.map((c) =>
                    (c.raw_code || c.item_name) === sig
                        ? { ...c, qty: c.qty + line.qty, line_total: +(c.line_total + line.line_total).toFixed(2) }
                        : c
                )
            );
            setToast(`+1 · ${line.item_name} bumped`);
        } else {
            setCart((prev) => [...prev, { ...line, key: `${now}-${Math.random()}` }]);
            setToast(`Added ${line.item_name}`);
        }
        lastScanRef.current = { code: sig, at: now };
        setCodeInput("");
        refocus();
    };

    const handleResolveCode = async (overrideCode?: string) => {
        const raw = (overrideCode ?? codeInput).trim().toUpperCase();
        if (!raw) return;
        const res = await apiFetch<{ parsed: any; candidates: DisambigCandidate[] }>("/api/pos/stickers/resolve/", {
            method: "POST",
            body: JSON.stringify({ code: raw }),
        });
        if (!res.parsed.valid) {
            setFallbackMode(res.parsed.least_certain === "SLAB" ? "SLAB" : "BASE_CODE");
            setFbBase(res.parsed.base_code || "KLM");
            setToast(res.parsed.warnings?.[0] || "Check sticker code");
            return;
        }
        if (res.candidates.length === 1) {
            pickCandidate(res.candidates[0], res.parsed.qty, res.parsed.unit, raw);
        } else if (res.candidates.length > 1) {
            setCandidates(res.candidates);
            setToast("Multiple items share slab — tap 1 or 2");
        }
    };

    const pickCandidate = (cand: DisambigCandidate, qty = 1, unit = "KG", raw = "") => {
        addOrBumpLine({
            item_name: `${cand.base_code} ${cand.label} (₹${cand.slab_price}/kg)`,
            raw_code: raw || `${cand.base_code}${cand.slab_price}`,
            price_slab_id: cand.slab_id,
            qty,
            unit,
            unit_price: Number(cand.slab_price),
            line_total: Number(cand.line_total),
        });
        setCandidates([]);
        setFallbackMode("NONE");
    };

    const grandTotal = cart.reduce((s, l) => s + l.line_total, 0);
    const cashNum = Number(cashPaid || 0);
    const upiNum = Number(upiPaid || 0);
    const udharNum = Number(udharAdded || 0);
    const changeDue = Math.max(0, +(cashNum + upiNum + udharNum - grandTotal).toFixed(2));

    const checkoutBill = async (printMode: "LOCAL" | "RELAY_A") => {
        if (!cart.length) return;
        const created = await apiFetch<any>("/api/pos/bills/", {
            method: "POST",
            body: JSON.stringify({
                counter_name: counterName,
                subtotal: grandTotal.toFixed(2),
                grand_total: grandTotal.toFixed(2),
                cash_paid: cashNum.toFixed(2),
                upi_paid: upiNum.toFixed(2),
                upi_verified: upiNum > 0 ? upiVerified : true,
                udhar_added: udharNum.toFixed(2),
                items: cart.map((c) => ({
                    item_name: c.item_name,
                    raw_code: c.raw_code || "",
                    price_slab_id: c.price_slab_id || null,
                    is_manual_item: Boolean(c.is_manual_item),
                    qty: c.qty,
                    unit: c.unit,
                    line_total: c.line_total,
                })),
            }),
        });

        if (printMode === "LOCAL") {
            buildEscPosReceipt({
                storeName,
                billNumber: created.bill_number,
                counter: counterName,
                items: cart.map((c) => ({ name: c.item_name, qtyLabel: `${c.qty}${c.unit}`, amount: c.line_total.toFixed(2) })),
                mrpSavings: "0.00",
                total: grandTotal.toFixed(2),
                isDuplicate: false,
                reprintCount: 0,
            });
            setToast(`Bill ${created.bill_number} ready for ESC/POS`);
        } else {
            await apiFetch("/api/pos/print-requests/", {
                method: "POST",
                body: JSON.stringify({
                    bill_id: created.id,
                    idempotency_key: `${created.id}-${counterName}`,
                    requested_from_counter: counterName,
                    target_counter: "Counter A",
                }),
            });
            setToast(`Requested Counter A thermal print for ${created.bill_number}`);
        }

        setCart([]);
        setCashPaid("");
        setUpiPaid("");
        setUpiVerified(false);
        setUdharAdded("");
        await loadShared();
        refocus();
    };

    return (
        <div className="space-y-3 pb-24">
            <div className="flex items-center justify-between bg-white border rounded-2xl px-3 py-2 text-xs">
                <span className="font-extrabold text-slate-900">{counterName}</span>
                <span className="inline-flex items-center gap-1 font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Counter A: Thermal Ready
                </span>
            </div>

            {toast && (
                <div className="bg-slate-900 text-white text-xs font-bold px-3 py-2 rounded-xl flex justify-between">
                    <span>{toast}</span>
                    <button onClick={() => setToast("")}>×</button>
                </div>
            )}

            {/* Counter A 1-tap relay banner (no auto-print mix-ups) */}
            {counterName === "Counter A" && relayJobs.length > 0 && (
                <div className="bg-amber-50 border border-amber-300 rounded-2xl p-3 flex items-center justify-between">
                    <div className="text-xs font-bold text-amber-950">
                        Print Counter B Bill ({relayJobs[0].bill_number} · ₹{relayJobs[0].grand_total})
                    </div>
                    <button
                        type="button"
                        onClick={async () => {
                            await apiFetch(`/api/pos/print-requests/${relayJobs[0].id}/ack/`, {
                                method: "POST",
                                body: JSON.stringify({ action: "CLAIM" }),
                            });
                            await apiFetch(`/api/pos/print-requests/${relayJobs[0].id}/ack/`, {
                                method: "POST",
                                body: JSON.stringify({ action: "PRINTED" }),
                            });
                            await loadShared();
                        }}
                        className="px-3 py-1.5 rounded-xl bg-amber-600 text-white text-xs font-extrabold"
                    >
                        Print Now
                    </button>
                </div>
            )}

            {/* Scan / Sticker Input + Pouch + Hold + Manual */}
            <div className="bg-white border rounded-2xl p-3 space-y-2">
                <div className="flex gap-2">
                    <input
                        ref={inputRef}
                        value={codeInput}
                        onChange={(e) => setCodeInput(e.target.value)}
                        onKeyDown={(e) => e.key === "Enter" && void handleResolveCode()}
                        placeholder="Scan barcode or sticker (KLM581KG / MSD65-250G)"
                        className="flex-1 px-3 py-2.5 rounded-xl border text-sm font-mono font-bold"
                    />
                    <button
                        type="button"
                        onClick={() => void handleResolveCode()}
                        className="px-4 py-2.5 rounded-xl bg-teal-700 text-white text-xs font-extrabold"
                    >
                        Add
                    </button>
                </div>

                <div className="flex flex-wrap gap-1.5">
                    <button
                        type="button"
                        onClick={() => setPouchOpen((v) => !v)}
                        className="px-3 py-1.5 rounded-xl bg-orange-100 text-orange-900 text-xs font-extrabold"
                    >
                        Pouch 2-Tap
                    </button>
                    <button
                        type="button"
                        onClick={() => setManualOpen(true)}
                        className="px-3 py-1.5 rounded-xl bg-slate-100 text-slate-800 text-xs font-extrabold inline-flex items-center gap-1"
                    >
                        <Plus className="w-3.5 h-3.5" /> Manual Item
                    </button>
                    <button
                        type="button"
                        onClick={() => {
                            if (!cart.length) return;
                            setParked((p) => [...p, { label: `Cart ${p.length + 1}`, lines: cart }]);
                            setCart([]);
                        }}
                        className="px-3 py-1.5 rounded-xl bg-amber-100 text-amber-900 text-xs font-extrabold inline-flex items-center gap-1"
                    >
                        <PauseCircle className="w-3.5 h-3.5" /> Hold ({parked.length})
                    </button>
                    <button
                        type="button"
                        onClick={() => setRetOpen(true)}
                        className="px-3 py-1.5 rounded-xl bg-rose-50 text-rose-800 text-xs font-extrabold inline-flex items-center gap-1"
                    >
                        <RotateCcw className="w-3.5 h-3.5" /> Return
                    </button>
                </div>

                {parked.length > 0 && (
                    <div className="flex gap-1.5 flex-wrap">
                        {parked.map((pk, idx) => (
                            <button
                                key={idx}
                                type="button"
                                onClick={() => {
                                    setCart(pk.lines);
                                    setParked((prev) => prev.filter((_, i) => i !== idx));
                                }}
                                className="px-2.5 py-1 rounded-lg bg-amber-500 text-white text-xs font-bold"
                            >
                                Resume {pk.label}
                            </button>
                        ))}
                    </div>
                )}

                {pouchOpen && (
                    <div className="border-t pt-2 space-y-2">
                        <div className="grid grid-cols-3 gap-1.5">
                            {POUCH_CODES.map((code) => (
                                <button
                                    key={code}
                                    type="button"
                                    onClick={() => setActivePouch(code)}
                                    className={`py-2 rounded-xl text-xs font-extrabold ${activePouch === code ? "bg-slate-900 text-white" : "bg-orange-50 text-orange-900"
                                        }`}
                                >
                                    {code}
                                </button>
                            ))}
                        </div>
                        <div className="grid grid-cols-2 gap-2">
                            <button
                                type="button"
                                onClick={() => void handleResolveCode(`${activePouch}100-1000G`)}
                                className="py-2.5 rounded-xl bg-teal-50 border border-teal-300 text-xs font-extrabold text-teal-900"
                            >
                                1000G · {activePouch}
                            </button>
                            <button
                                type="button"
                                onClick={() => void handleResolveCode(`${activePouch}100-250G`)}
                                className="py-2.5 rounded-xl bg-teal-50 border border-teal-300 text-xs font-extrabold text-teal-900"
                            >
                                250G · {activePouch}
                            </button>
                        </div>
                    </div>
                )}
            </div>

            {/* Shared-Slab Disambiguation Pills (1 / 2 shortcuts) */}
            {candidates.length > 1 && (
                <div className="bg-indigo-50 border border-indigo-300 rounded-2xl p-3 space-y-2">
                    <div className="text-xs font-extrabold text-indigo-950">Pick Variant (Keys 1 / 2):</div>
                    <div className="grid grid-cols-2 gap-2">
                        {candidates.map((c, idx) => (
                            <button
                                key={c.slab_id}
                                type="button"
                                onClick={() => pickCandidate(c)}
                                className="p-3 rounded-xl bg-white border-2 border-indigo-400 text-left"
                            >
                                <div className="text-xs font-black text-indigo-700">#{idx + 1} · ₹{c.slab_price}/kg</div>
                                <div className="text-sm font-bold text-slate-900">{c.label}</div>
                            </button>
                        ))}
                    </div>
                </div>
            )}

            {/* Least-Certainty-First Mismatch Fallback Sheet */}
            {fallbackMode !== "NONE" && (
                <div className="bg-red-50 border border-red-300 rounded-2xl p-3 space-y-2">
                    <div className="text-xs font-extrabold text-red-900 flex items-center gap-1">
                        <AlertTriangle className="w-4 h-4" /> Code Mismatch — Start at {fallbackMode}
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                        <input value={fbBase} onChange={(e) => setFbBase(e.target.value.toUpperCase())} className="px-2 py-2 rounded-xl border bg-white text-xs font-bold" placeholder="Base" />
                        <input value={fbSlab} onChange={(e) => setFbSlab(e.target.value)} inputMode="numeric" className="px-2 py-2 rounded-xl border bg-white text-xs font-bold" placeholder="Slab ₹" />
                        <input value={fbQty} onChange={(e) => setFbQty(e.target.value.toUpperCase())} className="px-2 py-2 rounded-xl border bg-white text-xs font-bold" placeholder="1000G" />
                    </div>
                    <button
                        type="button"
                        onClick={() => void handleResolveCode(`${fbBase}${fbSlab}-${fbQty}`)}
                        className="w-full py-2 rounded-xl bg-red-700 text-white text-xs font-extrabold"
                    >
                        Resolve Manual Sticker
                    </button>
                </div>
            )}

            {/* Inline Manual Item Drawer */}
            {manualOpen && (
                <div className="bg-white border-2 border-slate-900 rounded-2xl p-3 space-y-2">
                    <div className="text-xs font-extrabold">Manual Ad-Hoc Item (Cost Pending)</div>
                    <input value={manualName} onChange={(e) => setManualName(e.target.value)} placeholder="Item name" className="w-full px-3 py-2 rounded-xl border text-sm" />
                    <input value={manualPrice} onChange={(e) => setManualPrice(e.target.value)} inputMode="decimal" placeholder="Price ₹" className="w-full px-3 py-2 rounded-xl border text-sm" />
                    <div className="flex gap-2">
                        <button
                            type="button"
                            onClick={() => {
                                const p = Number(manualPrice || 0);
                                if (!manualName.trim() || p <= 0) return;
                                addOrBumpLine({ item_name: manualName.trim(), is_manual_item: true, qty: 1, unit: "PCS", unit_price: p, line_total: p });
                                setManualName("");
                                setManualPrice("");
                                setManualOpen(false);
                            }}
                            className="flex-1 py-2 rounded-xl bg-slate-900 text-white text-xs font-extrabold"
                        >
                            Add to Bill
                        </button>
                        <button type="button" onClick={() => setManualOpen(false)} className="px-3 py-2 rounded-xl bg-slate-100 text-xs font-bold">Cancel</button>
                    </div>
                </div>
            )}

            {/* Cart & Checkout */}
            <div className="bg-white border rounded-2xl p-3 space-y-2.5">
                <div className="flex justify-between items-center">
                    <span className="text-xs font-extrabold uppercase text-slate-500">Cart ({cart.length})</span>
                    <span className="text-xl font-black text-slate-900">₹{grandTotal.toFixed(2)}</span>
                </div>
                {cart.map((c) => (
                    <div key={c.key} className="flex justify-between text-xs border-b pb-1.5">
                        <span className="font-bold">{c.item_name} × {c.qty}{c.unit}</span>
                        <span className="font-extrabold">₹{c.line_total.toFixed(2)}</span>
                    </div>
                ))}

                {/* Quick cash denominations + change banner */}
                <div className="flex flex-wrap gap-1.5">
                    {[100, 200, 500, 2000].map((d) => (
                        <button key={d} type="button" onClick={() => setCashPaid(String(d))} className="px-2.5 py-1 rounded-lg bg-slate-100 text-xs font-bold">
                            ₹{d}
                        </button>
                    ))}
                    <button type="button" onClick={() => setCashPaid(grandTotal.toFixed(2))} className="px-2.5 py-1 rounded-lg bg-emerald-100 text-emerald-900 text-xs font-bold">
                        Exact
                    </button>
                </div>

                <div className="grid grid-cols-3 gap-2">
                    <input value={cashPaid} onChange={(e) => setCashPaid(e.target.value)} inputMode="decimal" placeholder="Cash ₹" className="px-2.5 py-2 rounded-xl border text-xs font-bold" />
                    <input value={upiPaid} onChange={(e) => setUpiPaid(e.target.value)} inputMode="decimal" placeholder="UPI ₹" className="px-2.5 py-2 rounded-xl border text-xs font-bold" />
                    <input value={udharAdded} onChange={(e) => setUdharAdded(e.target.value)} inputMode="decimal" placeholder="Khata ₹" className="px-2.5 py-2 rounded-xl border text-xs font-bold" />
                </div>

                {upiNum > 0 && (
                    <label className="flex items-center gap-2 text-xs font-bold text-indigo-900">
                        <input type="checkbox" checked={upiVerified} onChange={(e) => setUpiVerified(e.target.checked)} />
                        UPI Verified on Soundbox / Bank (unchecked stays flagged)
                    </label>
                )}

                <div className="bg-emerald-900 text-white rounded-xl px-3 py-2 flex justify-between items-center">
                    <span className="text-xs font-bold uppercase">Return Change</span>
                    <span className="text-lg font-black">₹{changeDue.toFixed(2)}</span>
                </div>

                <div className="grid grid-cols-2 gap-2">
                    <button
                        type="button"
                        onClick={() => void checkoutBill("LOCAL")}
                        className="py-3 rounded-xl bg-teal-700 text-white text-xs font-extrabold inline-flex items-center justify-center gap-1.5"
                    >
                        <Printer className="w-4 h-4" /> Save & Print
                    </button>
                    <button
                        type="button"
                        onClick={() => void checkoutBill("RELAY_A")}
                        className="py-3 rounded-xl bg-slate-900 text-white text-xs font-extrabold inline-flex items-center justify-center gap-1.5"
                    >
                        <Printer className="w-4 h-4" /> Request Print (A)
                    </button>
                </div>
            </div>

            {/* Shared Bill History -> Home Delivery Queue */}
            <div className="bg-white border rounded-2xl p-3 space-y-2">
                <div className="text-xs font-extrabold uppercase text-slate-500">Shared Bill History</div>
                {bills.slice(0, 10).map((b) => (
                    <div key={b.id} className="flex items-center justify-between text-xs border-b pb-1.5">
                        <div>
                            <span className="font-black">{b.bill_number}</span> · {b.counter_name} · ₹{b.grand_total}
                            {b.reprint_count > 0 && <span className="ml-1 text-amber-700 font-bold">DUPLICATE ×{b.reprint_count}</span>}
                        </div>
                        <button
                            type="button"
                            onClick={async () => {
                                await apiFetch("/api/pos/deliveries/", { method: "POST", body: JSON.stringify({ bill_id: b.id }) });
                                setToast(`${b.bill_number} queued for Rider`);
                            }}
                            className="px-2.5 py-1 rounded-lg bg-sky-50 text-sky-800 font-bold inline-flex items-center gap-1"
                        >
                            <Truck className="w-3.5 h-3.5" /> Queue Delivery
                        </button>
                    </div>
                ))}
            </div>

            {/* Direct No-Bill Return Modal */}
            {retOpen && (
                <div className="bg-white border-2 border-rose-500 rounded-2xl p-3 space-y-2">
                    <div className="text-xs font-extrabold text-rose-900">Direct Return (No Approval Needed)</div>
                    <input value={retRef} onChange={(e) => setRetRef(e.target.value)} placeholder="Original Bill # (optional)" className="w-full px-3 py-2 rounded-xl border text-xs" />
                    <select value={retTender} onChange={(e) => setRetTender(e.target.value as any)} className="w-full px-3 py-2 rounded-xl border text-xs font-bold">
                        <option value="CASH">CASH</option>
                        <option value="UPI">UPI</option>
                        <option value="KHATA_CREDIT">KHATA_CREDIT (requires customer)</option>
                    </select>
                    <input value={retAmount} onChange={(e) => setRetAmount(e.target.value)} inputMode="decimal" placeholder="Refund amount ₹" className="w-full px-3 py-2 rounded-xl border text-xs" />
                    <div className="flex gap-2">
                        <button
                            type="button"
                            onClick={async () => {
                                await apiFetch("/api/pos/returns/", {
                                    method: "POST",
                                    body: JSON.stringify({ counter_name: counterName, original_bill_ref: retRef, refund_tender: retTender, refund_amount: retAmount }),
                                });
                                setRetOpen(false);
                                setToast("Return recorded & audited");
                            }}
                            className="flex-1 py-2 rounded-xl bg-rose-700 text-white text-xs font-extrabold"
                        >
                            Process Return
                        </button>
                        <button type="button" onClick={() => setRetOpen(false)} className="px-3 py-2 rounded-xl bg-slate-100 text-xs font-bold">Close</button>
                    </div>
                </div>
            )}

            {/* Day Expense & Per-Counter Blind Cash Close */}
            <div className="bg-white border rounded-2xl p-3 space-y-2">
                <div className="text-xs font-extrabold uppercase text-slate-500">Day Expense & Blind Cash Close</div>
                <div className="flex gap-2">
                    <input value={expLabel} onChange={(e) => setExpLabel(e.target.value)} placeholder="Tea / water" className="flex-1 px-2.5 py-2 rounded-xl border text-xs" />
                    <input value={expAmount} onChange={(e) => setExpAmount(e.target.value)} inputMode="decimal" placeholder="₹" className="w-24 px-2.5 py-2 rounded-xl border text-xs" />
                    <button
                        type="button"
                        onClick={async () => {
                            await apiFetch("/api/pos/expenses/", { method: "POST", body: JSON.stringify({ counter_name: counterName, label: expLabel, amount: expAmount }) });
                            setExpLabel("");
                            setExpAmount("");
                            setToast("Day expense deducted");
                        }}
                        className="px-3 py-2 rounded-xl bg-slate-800 text-white text-xs font-bold"
                    >
                        Deduct
                    </button>
                </div>
                {role !== "RIDER" && (
                    <div className="flex gap-2 pt-1">
                        <input value={blindCash} onChange={(e) => setBlindCash(e.target.value)} inputMode="decimal" placeholder="Blind drawer count ₹" className="flex-1 px-2.5 py-2 rounded-xl border text-xs" />
                        <button
                            type="button"
                            onClick={async () => {
                                await apiFetch("/api/pos/cash-close/", { method: "POST", body: JSON.stringify({ counter_name: counterName, counted_cash: blindCash }) });
                                setBlindCash("");
                                setToast("Blind cash close submitted");
                            }}
                            className="px-3 py-2 rounded-xl bg-emerald-700 text-white text-xs font-extrabold"
                        >
                            Close Drawer
                        </button>
                    </div>
                )}
            </div>
        </div>
    );
}