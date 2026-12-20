import { useEffect, useRef, useState } from "react";
import {
    ScanBarcode,
    Search,
    PlusCircle,
    Wifi,
    WifiOff,
    CheckCircle2,
    Sparkles,
    Pencil,
    Trash2,
    X,
    Mic,
    MicOff,
} from "lucide-react";
import { apiFetch } from "../api/client";
import { db, type LocalProduct } from "../db/localDb";
import BarcodeScannerModal from "./BarcodeScannerModal";

type OutboxActionType = "PRODUCT_CREATE" | "PRODUCT_UPDATE" | "PRODUCT_DELETE";

interface ExtendedOutboxItem {
    id?: number;
    type: OutboxActionType;
    payload: Record<string, unknown>;
    created_at: string;
}

const UNIT_OPTIONS = [
    { value: "G", label: "g" },
    { value: "KG", label: "kg" },
    { value: "L", label: "l" },
    { value: "PCS", label: "pcs" },
] as const;

function parseUnitAndNumber(rawLabel: string): { unitType: string; unitNumber: string; isLoose: boolean } {
    const text = (rawLabel || "").toLowerCase();
    const match = text.match(/(\d+(?:\.\d+)?)\s*(kg|g|gm|gms|ml|l|lt|pcs|pc)\b/);
    if (!match) {
        return { unitType: "PCS", unitNumber: "", isLoose: false };
    }
    const num = match[1];
    const unit = match[2];
    if (unit === "kg") {
        return { unitType: "KG", unitNumber: num, isLoose: true };
    }
    if (unit === "g" || unit === "gm" || unit === "gms") {
        return { unitType: "G", unitNumber: num, isLoose: false };
    }
    if (unit === "l" || unit === "lt" || unit === "ml") {
        return { unitType: "L", unitNumber: num, isLoose: false };
    }
    return { unitType: "PCS", unitNumber: num, isLoose: false };
}

function formatPackLabel(unitNumber: string, unitType: string): string {
    const num = unitNumber.trim();
    if (!num) return "";
    const unitMap: Record<string, string> = {
        G: "g",
        KG: "kg",
        L: "l",
        PCS: "pcs",
    };
    return `${num} ${unitMap[unitType] || unitType.toLowerCase()}`;
}

export default function ProductLogger() {
    const [products, setProducts] = useState<LocalProduct[]>([]);
    const [search, setSearch] = useState("");
    const [scanning, setScanning] = useState(false);
    const [listening, setListening] = useState(false);
    const [online, setOnline] = useState(navigator.onLine);
    const [pendingCount, setPendingCount] = useState(0);
    const [statusMsg, setStatusMsg] = useState<{ type: "ok" | "info" | "err"; text: string } | null>(null);

    const nameInputRef = useRef<HTMLInputElement | null>(null);
    const unitNumberInputRef = useRef<HTMLInputElement | null>(null);

    // Create form state
    const [barcode, setBarcode] = useState("");
    const [name, setName] = useState("");
    const [brand, setBrand] = useState("");
    const [unitType, setUnitType] = useState("PCS");
    const [unitNumber, setUnitNumber] = useState("");
    const [purchaseCost, setPurchaseCost] = useState("");
    const [mrp, setMrp] = useState("");
    const [storePrice, setStorePrice] = useState("");
    const [stock, setStock] = useState("10");
    const [isLoose, setIsLoose] = useState(false);
    const [isPouch, setIsPouch] = useState(false);
    const [pouchCode, setPouchCode] = useState("");
    const [saving, setSaving] = useState(false);

    // Edit modal state
    const [editing, setEditing] = useState<LocalProduct | null>(null);
    const [editName, setEditName] = useState("");
    const [editBarcode, setEditBarcode] = useState("");
    const [editUnitType, setEditUnitType] = useState("PCS");
    const [editUnitNumber, setEditUnitNumber] = useState("");
    const [editCost, setEditCost] = useState("");
    const [editMrp, setEditMrp] = useState("");
    const [editPrice, setEditPrice] = useState("");
    const [editStock, setEditStock] = useState("");
    const [editPouchCode, setEditPouchCode] = useState("");
    const [savingEdit, setSavingEdit] = useState(false);

    useEffect(() => {
        const onOnline = () => {
            setOnline(true);
            void syncAndReload();
        };
        const onOffline = () => setOnline(false);

        window.addEventListener("online", onOnline);
        window.addEventListener("offline", onOffline);
        void syncAndReload();

        return () => {
            window.removeEventListener("online", onOnline);
            window.removeEventListener("offline", onOffline);
        };
    }, []);

    async function refreshLocalState() {
        const all = await db.products.orderBy("updated_at").reverse().toArray();
        setProducts(all.filter((p) => !p.pending_delete));
        setPendingCount(await db.outbox.count());
    }

    async function syncOutbox() {
        const queued = (await db.outbox.toArray()) as unknown as ExtendedOutboxItem[];
        for (const item of queued) {
            try {
                if (item.type === "PRODUCT_CREATE") {
                    const created = await apiFetch<LocalProduct>("/api/catalog/products/", {
                        method: "POST",
                        body: JSON.stringify(item.payload),
                    });
                    const localTempId = String(item.payload._local_id || "");
                    if (localTempId) await db.products.delete(localTempId);
                    await db.products.put(created);
                } else if (item.type === "PRODUCT_UPDATE") {
                    const { id, ...rest } = item.payload as { id: string;[k: string]: unknown };
                    const res = await apiFetch<{ product: LocalProduct }>(`/api/catalog/products/${id}/`, {
                        method: "PATCH",
                        body: JSON.stringify(rest),
                    });
                    await db.products.put(res.product);
                } else if (item.type === "PRODUCT_DELETE") {
                    const { id } = item.payload as { id: string };
                    await apiFetch(`/api/catalog/products/${id}/`, { method: "DELETE" });
                    await db.products.delete(id);
                }

                if (item.id !== undefined) await db.outbox.delete(item.id);
            } catch {
                break;
            }
        }
        setPendingCount(await db.outbox.count());
    }

    async function syncAndReload() {
        await refreshLocalState();
        if (navigator.onLine) {
            try {
                await syncOutbox();
                const remote = await apiFetch<LocalProduct[]>("/api/catalog/products/");
                await db.products.bulkPut(remote);
            } catch { }
            await refreshLocalState();
        }
    }

    function startVoiceInput(target: "create" | "edit" = "create") {
        const SpeechRecognition =
            (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
        if (!SpeechRecognition) {
            setStatusMsg({ type: "err", text: "Voice typing not supported in this browser." });
            return;
        }

        const recognition = new SpeechRecognition();
        recognition.lang = "en-IN";
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        setListening(true);
        recognition.onresult = (event: any) => {
            const spoken = String(event.results?.[0]?.[0]?.transcript || "").trim();
            if (spoken) {
                const formatted = spoken.charAt(0).toUpperCase() + spoken.slice(1);
                if (target === "edit") {
                    setEditName(formatted);
                } else {
                    setName(formatted);
                }
                setStatusMsg({ type: "ok", text: `Heard: "${formatted}"` });
            }
        };
        recognition.onerror = () => {
            setListening(false);
            setStatusMsg({ type: "info", text: "Couldn't hear clearly — tap mic and speak again." });
        };
        recognition.onend = () => setListening(false);
        recognition.start();
    }

    async function handleBarcodeLookup(code: string) {
        setScanning(false);
        const clean = code.trim();
        if (!clean) return;
        setBarcode(clean);
        setStatusMsg({ type: "info", text: `Fetching info for ${clean}...` });

        const localMatch = await db.products.where("barcode").equals(clean).first();
        if (localMatch && !localMatch.pending_delete) {
            setStatusMsg({
                type: "err",
                text: `Already logged: ${localMatch.name} (₹${localMatch.store_price})`,
            });
            return;
        }

        if (!navigator.onLine) {
            setStatusMsg({ type: "info", text: "Offline: speak or type product name & price." });
            nameInputRef.current?.focus();
            return;
        }

        try {
            const res = await apiFetch<any>(`/api/catalog/lookup-barcode/${encodeURIComponent(clean)}/`);
            if (res.found && res.source === "store") {
                setStatusMsg({
                    type: "err",
                    text: `Already in store: ${res.product.name} (₹${res.product.store_price})`,
                });
            } else if (res.found && (res.source === "internet" || res.source === "global")) {
                const fetchedName = res.suggestion.name || "";
                const fetchedQty = res.suggestion.pack_size_label || "";
                const parsed = parseUnitAndNumber(`${fetchedQty} ${fetchedName}`);
                setName(fetchedName);
                setBrand(res.suggestion.brand || "");
                setUnitType(res.suggestion.unit_type || parsed.unitType);
                setUnitNumber(parsed.unitNumber);
                setIsLoose(parsed.isLoose);
                setStatusMsg({
                    type: "ok",
                    text:
                        res.source === "global"
                            ? "Auto-filled from Store Network! Enter price & save."
                            : "Auto-filled from OpenFoodFacts! Enter price & save.",
                });
                nameInputRef.current?.focus();
            } else {
                setStatusMsg({ type: "info", text: "Not in online database — tap Mic to speak name & save." });
                nameInputRef.current?.focus();
            }
        } catch {
            setStatusMsg({ type: "info", text: "Network slow — tap Mic to speak product name & save." });
            nameInputRef.current?.focus();
        }
    }

    async function handleSave(e: React.FormEvent) {
        e.preventDefault();
        if (!name.trim() || !storePrice.trim()) return;
        setSaving(true);
        setStatusMsg(null);

        const localTempId = `offline-${Date.now()}`;
        const packLabel = formatPackLabel(unitNumber, unitType);

        const payload = {
            barcode: barcode.trim(),
            name: name.trim(),
            brand: brand.trim(),
            pack_size_label: packLabel,
            aliases: "",
            purchase_cost: purchaseCost.trim() || null,
            mrp: mrp.trim() || null,
            store_price: storePrice.trim(),
            current_stock: stock.trim() || "0",
            unit_type: isLoose ? "KG" : unitType,
            is_loose: isLoose,
            is_pouch_staple: isPouch,
            pouch_code: isPouch ? pouchCode.trim().toUpperCase() : "",
            pouch_weights_g: isPouch ? [250, 500, 1000] : [],
        };

        try {
            if (navigator.onLine) {
                const created = await apiFetch<LocalProduct>("/api/catalog/products/", {
                    method: "POST",
                    body: JSON.stringify(payload),
                });
                await db.products.put(created);
            } else {
                await db.outbox.add({
                    type: "PRODUCT_CREATE",
                    payload: { ...payload, _local_id: localTempId },
                    created_at: new Date().toISOString(),
                } as any);

                await db.products.put({
                    id: localTempId,
                    name: payload.name,
                    brand: payload.brand,
                    category: "General",
                    aliases: "",
                    barcode: payload.barcode,
                    unit_type: payload.unit_type,
                    pack_size_label: payload.pack_size_label,
                    is_loose: payload.is_loose,
                    is_pouch_staple: payload.is_pouch_staple,
                    pouch_code: payload.pouch_code,
                    pouch_color: "#f97316",
                    pouch_weights_g: payload.pouch_weights_g,
                    purchase_cost: payload.purchase_cost || "",
                    mrp: payload.mrp || "",
                    store_price: payload.store_price,
                    current_stock: payload.current_stock,
                    version: 1,
                    updated_at: new Date().toISOString(),
                    pending_sync: true,
                });
            }

            setBarcode("");
            setName("");
            setBrand("");
            setUnitType("PCS");
            setUnitNumber("");
            setPurchaseCost("");
            setMrp("");
            setStorePrice("");
            setIsLoose(false);
            setIsPouch(false);
            setPouchCode("");

            await refreshLocalState();
            setStatusMsg({ type: "ok", text: `Saved "${payload.name}"! Ready for next item.` });
        } catch (err: any) {
            setStatusMsg({ type: "err", text: err.message || "Failed to save product" });
        } finally {
            setSaving(false);
        }
    }

    function openEdit(p: LocalProduct) {
        const parsed = parseUnitAndNumber(p.pack_size_label || "");
        setEditing(p);
        setEditName(p.name);
        setEditBarcode(p.barcode || "");
        setEditUnitType(p.unit_type || parsed.unitType || "PCS");
        setEditUnitNumber(parsed.unitNumber);
        setEditCost(p.purchase_cost || "");
        setEditMrp(p.mrp || "");
        setEditPrice(p.store_price || "");
        setEditStock(p.current_stock || "0");
        setEditPouchCode(p.pouch_code || "");
    }

    async function handleSaveEdit(e: React.FormEvent) {
        e.preventDefault();
        if (!editing) return;
        setSavingEdit(true);

        const packLabel = formatPackLabel(editUnitNumber, editUnitType);
        const patchPayload = {
            name: editName.trim(),
            barcode: editBarcode.trim(),
            pack_size_label: packLabel,
            unit_type: editUnitType,
            aliases: editing.aliases || "",
            purchase_cost: editCost.trim() || null,
            mrp: editMrp.trim() || null,
            store_price: editPrice.trim(),
            current_stock: editStock.trim() || "0",
            pouch_code: editPouchCode.trim().toUpperCase(),
            is_pouch_staple: Boolean(editPouchCode.trim()),
            base_version: editing.version,
        };

        try {
            if (navigator.onLine && !editing.id.startsWith("offline-")) {
                const res = await apiFetch<{ product: LocalProduct; price_conflict_flagged?: boolean }>(
                    `/api/catalog/products/${editing.id}/`,
                    { method: "PATCH", body: JSON.stringify(patchPayload) }
                );
                await db.products.put(res.product);
                setStatusMsg({
                    type: res.price_conflict_flagged ? "info" : "ok",
                    text: res.price_conflict_flagged
                        ? "Updated, but price conflict was flagged in Owner Exception Inbox."
                        : `Updated "${res.product.name}".`,
                });
            } else {
                const updatedLocal: LocalProduct = {
                    ...editing,
                    name: patchPayload.name,
                    barcode: patchPayload.barcode,
                    pack_size_label: patchPayload.pack_size_label,
                    unit_type: patchPayload.unit_type,
                    purchase_cost: patchPayload.purchase_cost || "",
                    mrp: patchPayload.mrp || "",
                    store_price: patchPayload.store_price,
                    current_stock: patchPayload.current_stock,
                    pouch_code: patchPayload.pouch_code,
                    is_pouch_staple: patchPayload.is_pouch_staple,
                    updated_at: new Date().toISOString(),
                    pending_sync: true,
                };
                await db.products.put(updatedLocal);

                if (!editing.id.startsWith("offline-")) {
                    await db.outbox.add({
                        type: "PRODUCT_UPDATE",
                        payload: { id: editing.id, ...patchPayload },
                        created_at: new Date().toISOString(),
                    } as any);
                }
                setStatusMsg({ type: "info", text: "Saved edit offline — will sync automatically." });
            }

            setEditing(null);
            await refreshLocalState();
        } catch (err: any) {
            setStatusMsg({ type: "err", text: err.message || "Could not update product" });
        } finally {
            setSavingEdit(false);
        }
    }

    async function handleDelete(p: LocalProduct) {
        const ok = window.confirm(`Remove "${p.name}" from active catalog?`);
        if (!ok) return;

        try {
            if (navigator.onLine && !p.id.startsWith("offline-")) {
                await apiFetch(`/api/catalog/products/${p.id}/`, { method: "DELETE" });
                await db.products.delete(p.id);
            } else if (!p.id.startsWith("offline-")) {
                await db.products.put({ ...p, pending_delete: true, pending_sync: true });
                await db.outbox.add({
                    type: "PRODUCT_DELETE",
                    payload: { id: p.id },
                    created_at: new Date().toISOString(),
                } as any);
            } else {
                await db.products.delete(p.id);
            }

            await refreshLocalState();
            setStatusMsg({ type: "ok", text: `Removed "${p.name}".` });
        } catch (err: any) {
            setStatusMsg({ type: "err", text: err.message || "Could not delete product" });
        }
    }

    const profit = purchaseCost && storePrice ? Number(storePrice) - Number(purchaseCost) : null;
    const savings = mrp && storePrice ? Number(mrp) - Number(storePrice) : null;

    const filtered = products.filter((p) => {
        const q = search.toLowerCase();
        return (
            !q ||
            p.name.toLowerCase().includes(q) ||
            p.barcode.includes(q) ||
            p.pouch_code.toLowerCase().includes(q)
        );
    });

    return (
        <div className="space-y-4 pb-24">
            {/* Online / Sync Bar */}
            <div className="flex items-center justify-between text-xs px-3 py-2 rounded-xl bg-white border border-slate-200">
                <span
                    className={`flex items-center gap-1.5 font-semibold ${online ? "text-emerald-700" : "text-amber-700"
                        }`}
                >
                    {online ? <Wifi size={14} /> : <WifiOff size={14} />}
                    {online ? "Online & Synced" : "Offline Mode (Saving Locally)"}
                </span>
                <span className="font-semibold text-slate-600">
                    {products.length} items logged {pendingCount > 0 ? `• ${pendingCount} queued` : ""}
                </span>
            </div>

            {/* Big 1-Tap Barcode Scan Button */}
            <button
                type="button"
                onClick={() => setScanning(true)}
                className="w-full py-4 rounded-2xl bg-teal-700 text-white font-bold text-lg shadow-md flex items-center justify-center gap-3 active:scale-98"
            >
                <ScanBarcode size={26} /> Scan Product Barcode
            </button>

            {statusMsg && (
                <div
                    className={`p-3 rounded-xl text-sm font-medium flex items-center gap-2 ${statusMsg.type === "ok"
                        ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                        : statusMsg.type === "err"
                            ? "bg-red-50 text-red-700 border border-red-200"
                            : "bg-sky-50 text-sky-800 border border-sky-200"
                        }`}
                >
                    {statusMsg.type === "ok" ? <Sparkles size={16} /> : <CheckCircle2 size={16} />}
                    <span>{statusMsg.text}</span>
                </div>
            )}

            {/* Product Entry Form */}
            <form
                onSubmit={handleSave}
                className="bg-white rounded-2xl p-4 shadow-sm border border-slate-200 space-y-3"
            >
                <div className="flex gap-2">
                    <input
                        value={barcode}
                        onChange={(e) => setBarcode(e.target.value)}
                        placeholder="Barcode (optional)"
                        className="flex-1 px-3 py-2.5 rounded-xl border border-slate-300 text-sm"
                    />
                    <button
                        type="button"
                        onClick={() => void handleBarcodeLookup(barcode)}
                        className="px-3 py-2.5 rounded-xl bg-slate-100 text-slate-700 text-xs font-bold"
                    >
                        Fetch Info
                    </button>
                </div>

                {/* Product Name + Tap-to-Speak Mic */}
                <div className="flex gap-2">
                    <input
                        ref={nameInputRef}
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="Product Name * (or tap Mic)"
                        className="flex-1 px-3 py-3 rounded-xl border border-slate-300 font-medium"
                        required
                    />
                    <button
                        type="button"
                        onClick={() => startVoiceInput("create")}
                        className={`px-3.5 rounded-xl font-bold flex items-center justify-center ${listening
                            ? "bg-red-600 text-white animate-pulse"
                            : "bg-teal-50 text-teal-700 border border-teal-200"
                            }`}
                        title="Tap and speak product name"
                    >
                        {listening ? <MicOff size={20} /> : <Mic size={20} />}
                    </button>
                </div>

                {/* Unit Selector: g | kg | l | pcs */}
                <div>
                    <label className="text-[11px] font-bold text-slate-500 block mb-1">Unit:</label>
                    <div className="grid grid-cols-4 gap-1.5">
                        {UNIT_OPTIONS.map((u) => {
                            const selected = unitType === u.value;
                            return (
                                <button
                                    key={u.value}
                                    type="button"
                                    onClick={() => {
                                        setUnitType(u.value);
                                        setIsLoose(u.value === "KG");
                                        unitNumberInputRef.current?.focus();
                                    }}
                                    className={`py-2.5 rounded-xl text-sm font-bold border ${selected
                                        ? "bg-slate-900 text-white border-slate-900"
                                        : "bg-slate-50 text-slate-700 border-slate-200"
                                        }`}
                                >
                                    {u.label}
                                </button>
                            );
                        })}
                    </div>
                </div>

                {/* Unit Number (launches numeric keypad immediately on mobile) */}
                <div>
                    <label className="text-[11px] font-bold text-slate-500 block mb-1">Unit number:</label>
                    <input
                        ref={unitNumberInputRef}
                        type="number"
                        inputMode="decimal"
                        step="any"
                        value={unitNumber}
                        onChange={(e) => setUnitNumber(e.target.value)}
                        placeholder={`Enter quantity in ${unitType.toLowerCase()}`}
                        className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-base font-semibold"
                    />
                </div>

                {/* Three Price Anchors */}
                <div className="grid grid-cols-3 gap-2 pt-1">
                    <div>
                        <label className="text-[11px] font-bold text-slate-500">Purchase ₹</label>
                        <input
                            type="number"
                            inputMode="decimal"
                            step="0.01"
                            value={purchaseCost}
                            onChange={(e) => setPurchaseCost(e.target.value)}
                            placeholder="Cost"
                            className="w-full px-2.5 py-2.5 rounded-xl border border-slate-300 text-base font-semibold"
                        />
                    </div>
                    <div>
                        <label className="text-[11px] font-bold text-slate-500">MRP ₹</label>
                        <input
                            type="number"
                            inputMode="decimal"
                            step="0.01"
                            value={mrp}
                            onChange={(e) => setMrp(e.target.value)}
                            placeholder="MRP"
                            className="w-full px-2.5 py-2.5 rounded-xl border border-slate-300 text-base font-semibold"
                        />
                    </div>
                    <div>
                        <label className="text-[11px] font-bold text-teal-700">Store Price ₹ *</label>
                        <input
                            type="number"
                            inputMode="decimal"
                            step="0.01"
                            value={storePrice}
                            onChange={(e) => setStorePrice(e.target.value)}
                            placeholder="Sell ₹"
                            className="w-full px-2.5 py-2.5 rounded-xl border-2 border-teal-600 text-base font-bold"
                            required
                        />
                    </div>
                </div>

                {(profit !== null || savings !== null) && (
                    <div className="flex justify-between text-xs px-3 py-2 rounded-xl bg-slate-50 border border-slate-200">
                        <span
                            className={
                                profit !== null && profit < 0 ? "text-red-600 font-bold" : "text-emerald-700 font-bold"
                            }
                        >
                            {profit !== null ? `Profit: ₹${profit.toFixed(2)}` : "Profit: Cost Pending"}
                        </span>
                        <span className="text-sky-700 font-bold">
                            {savings !== null && savings > 0 ? `Customer Saves: ₹${savings.toFixed(2)}` : ""}
                        </span>
                    </div>
                )}

                <div className="flex flex-wrap items-center gap-4 pt-1 text-sm">
                    <label className="flex items-center gap-2 font-medium">
                        <input
                            type="checkbox"
                            checked={isLoose}
                            onChange={(e) => {
                                setIsLoose(e.target.checked);
                                if (e.target.checked) setUnitType("KG");
                            }}
                            className="w-4 h-4"
                        />
                        Loose (per kg)
                    </label>
                    <label className="flex items-center gap-2 font-medium">
                        <input
                            type="checkbox"
                            checked={isPouch}
                            onChange={(e) => setIsPouch(e.target.checked)}
                            className="w-4 h-4"
                        />
                        Pouch Shortcut
                    </label>
                    <div className="ml-auto flex items-center gap-1.5">
                        <span className="text-xs text-slate-500">Stock:</span>
                        <input
                            type="number"
                            inputMode="numeric"
                            value={stock}
                            onChange={(e) => setStock(e.target.value)}
                            className="w-16 px-2 py-1 rounded-lg border border-slate-300 text-sm text-center"
                        />
                    </div>
                </div>

                {isPouch && (
                    <input
                        value={pouchCode}
                        onChange={(e) => setPouchCode(e.target.value.toUpperCase())}
                        placeholder="Pouch Short Code (e.g. MSD, MGD, CND, BSN)"
                        className="w-full px-3 py-2 rounded-xl border border-orange-300 bg-orange-50 text-sm font-bold uppercase"
                    />
                )}

                <button
                    type="submit"
                    disabled={saving}
                    className="w-full py-3.5 rounded-xl bg-slate-900 text-white font-bold text-base flex items-center justify-center gap-2"
                >
                    <PlusCircle size={20} /> {saving ? "Saving..." : "Save Product"}
                </button>
            </form>

            {/* Logged Products List */}
            <div className="space-y-2">
                <div className="relative">
                    <Search size={18} className="absolute left-3 top-3 text-slate-400" />
                    <input
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        placeholder="Search logged items or barcode..."
                        className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-white border border-slate-200 text-sm"
                    />
                </div>

                {filtered.map((p) => (
                    <div
                        key={p.id}
                        className="bg-white p-3 rounded-xl border border-slate-200 flex items-center justify-between gap-3"
                    >
                        <div className="min-w-0">
                            <div className="font-bold text-slate-900 text-sm flex items-center gap-1.5 flex-wrap">
                                <span className="truncate">{p.name}</span>
                                {p.pouch_code && (
                                    <span className="px-1.5 py-0.5 text-[10px] rounded bg-orange-100 text-orange-800 font-bold">
                                        {p.pouch_code}
                                    </span>
                                )}
                            </div>
                            <div className="text-xs text-slate-500">
                                {p.barcode || "No barcode"} • {p.pack_size_label || p.unit_type} • Stock:{" "}
                                {p.current_stock}
                                {p.pending_sync ? " • Pending Sync" : ""}
                            </div>
                        </div>

                        <div className="text-right shrink-0">
                            <div className="font-bold text-teal-700 text-base">₹{p.store_price}</div>
                            {p.mrp && <div className="text-[11px] text-slate-400 line-through">MRP ₹{p.mrp}</div>}
                            <div className="flex items-center gap-1.5 mt-1 justify-end">
                                <button
                                    type="button"
                                    onClick={() => openEdit(p)}
                                    className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 text-xs font-bold flex items-center gap-1"
                                >
                                    <Pencil size={12} /> Edit
                                </button>
                                <button
                                    type="button"
                                    onClick={() => void handleDelete(p)}
                                    className="px-2.5 py-1 rounded-lg bg-red-50 text-red-700 text-xs font-bold flex items-center gap-1"
                                >
                                    <Trash2 size={12} /> Delete
                                </button>
                            </div>
                        </div>
                    </div>
                ))}
            </div>

            {/* Edit Product Modal */}
            {editing && (
                <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
                    <form
                        onSubmit={handleSaveEdit}
                        className="w-full max-w-sm bg-white rounded-2xl p-4 space-y-3 shadow-xl"
                    >
                        <div className="flex items-center justify-between">
                            <h3 className="font-bold text-base text-slate-900">Edit Product</h3>
                            <button
                                type="button"
                                onClick={() => setEditing(null)}
                                className="p-1 rounded-lg bg-slate-100 text-slate-600"
                            >
                                <X size={18} />
                            </button>
                        </div>

                        <div className="flex gap-2">
                            <input
                                value={editName}
                                onChange={(e) => setEditName(e.target.value)}
                                placeholder="Product Name"
                                className="flex-1 px-3 py-2.5 rounded-xl border border-slate-300 font-medium"
                                required
                            />
                            <button
                                type="button"
                                onClick={() => startVoiceInput("edit")}
                                className="px-3 rounded-xl bg-teal-50 text-teal-700 border border-teal-200"
                            >
                                <Mic size={18} />
                            </button>
                        </div>

                        <div>
                            <label className="text-[11px] font-bold text-slate-500 block mb-1">Unit:</label>
                            <div className="grid grid-cols-4 gap-1.5">
                                {UNIT_OPTIONS.map((u) => (
                                    <button
                                        key={u.value}
                                        type="button"
                                        onClick={() => setEditUnitType(u.value)}
                                        className={`py-2 rounded-lg text-xs font-bold border ${editUnitType === u.value
                                            ? "bg-slate-900 text-white border-slate-900"
                                            : "bg-slate-50 text-slate-700 border-slate-200"
                                            }`}
                                    >
                                        {u.label}
                                    </button>
                                ))}
                            </div>
                        </div>

                        <div className="grid grid-cols-2 gap-2">
                            <div>
                                <label className="text-[11px] font-bold text-slate-500 block mb-1">Unit number:</label>
                                <input
                                    type="number"
                                    inputMode="decimal"
                                    step="any"
                                    value={editUnitNumber}
                                    onChange={(e) => setEditUnitNumber(e.target.value)}
                                    placeholder="Quantity"
                                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm font-semibold"
                                />
                            </div>
                            <div>
                                <label className="text-[11px] font-bold text-slate-500 block mb-1">Barcode:</label>
                                <input
                                    value={editBarcode}
                                    onChange={(e) => setEditBarcode(e.target.value)}
                                    placeholder="Barcode"
                                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"
                                />
                            </div>
                        </div>

                        <div className="grid grid-cols-3 gap-2">
                            <input
                                type="number"
                                inputMode="decimal"
                                step="0.01"
                                value={editCost}
                                onChange={(e) => setEditCost(e.target.value)}
                                placeholder="Cost ₹"
                                className="px-2.5 py-2 rounded-xl border border-slate-300 text-sm"
                            />
                            <input
                                type="number"
                                inputMode="decimal"
                                step="0.01"
                                value={editMrp}
                                onChange={(e) => setEditMrp(e.target.value)}
                                placeholder="MRP ₹"
                                className="px-2.5 py-2 rounded-xl border border-slate-300 text-sm"
                            />
                            <input
                                type="number"
                                inputMode="decimal"
                                step="0.01"
                                value={editPrice}
                                onChange={(e) => setEditPrice(e.target.value)}
                                placeholder="Sell ₹"
                                className="px-2.5 py-2 rounded-xl border-2 border-teal-600 text-sm font-bold"
                                required
                            />
                        </div>

                        <div className="grid grid-cols-2 gap-2">
                            <input
                                type="number"
                                inputMode="numeric"
                                value={editStock}
                                onChange={(e) => setEditStock(e.target.value)}
                                placeholder="Stock"
                                className="px-3 py-2 rounded-xl border border-slate-300 text-sm"
                            />
                            <input
                                value={editPouchCode}
                                onChange={(e) => setEditPouchCode(e.target.value.toUpperCase())}
                                placeholder="Pouch (MSD)"
                                className="px-3 py-2 rounded-xl border border-slate-300 text-sm uppercase"
                            />
                        </div>

                        <div className="flex gap-2 pt-1">
                            <button
                                type="button"
                                onClick={() => setEditing(null)}
                                className="flex-1 py-2.5 rounded-xl bg-slate-100 text-slate-700 font-bold text-sm"
                            >
                                Cancel
                            </button>
                            <button
                                type="submit"
                                disabled={savingEdit}
                                className="flex-1 py-2.5 rounded-xl bg-teal-700 text-white font-bold text-sm"
                            >
                                {savingEdit ? "Saving..." : "Save Changes"}
                            </button>
                        </div>
                    </form>
                </div>
            )}

            {scanning && (
                <BarcodeScannerModal
                    onDetected={(code) => void handleBarcodeLookup(code)}
                    onClose={() => setScanning(false)}
                />
            )}
        </div>
    );
}