import { useEffect, useState } from "react";
import { apiFetch } from "../api/client";

type Period = "day" | "week" | "month";

interface AnalyticsPayload {
    revenue: string;
    confirmed_profit: string;
    cost_pending_items: number;
    mrp_savings: string;
    extra_discounts: string;
    cash_sales: string;
    upi_verified: string;
    upi_unverified: string;
    udhar_issued: string;
    pending_rider_handoff: string;
    no_bill_returns_flagged: Array<{ biller_code: string; count: number }>;
    product_profile: Array<{
        item_name: string;
        counter_name: string;
        bucket: string;
        qty_sold: string;
        revenue: string;
    }>;
    dead_stock: Array<{ name: string; days_idle: number }>;
}

export default function OwnerAnalyticsDashboard() {
    const [period, setPeriod] = useState<Period>("day");
    const [counter, setCounter] = useState<string>("ALL");
    const [data, setData] = useState<AnalyticsPayload | null>(null);

    useEffect(() => {
        void apiFetch<AnalyticsPayload>(
            `/api/pos/owner-analytics/?period=${period}&counter=${encodeURIComponent(counter)}`
        ).then(setData);
    }, [period, counter]);

    return (
        <div className="space-y-4 pb-24">
            <div className="flex flex-wrap gap-2 items-center justify-between">
                <div className="flex gap-1.5">
                    {(["day", "week", "month"] as Period[]).map((p) => (
                        <button
                            key={p}
                            type="button"
                            onClick={() => setPeriod(p)}
                            className={`px-3 py-1.5 rounded-xl text-xs font-extrabold uppercase ${period === p ? "bg-slate-900 text-white" : "bg-white border text-slate-700"
                                }`}
                        >
                            {p}
                        </button>
                    ))}
                </div>
                <select
                    value={counter}
                    onChange={(e) => setCounter(e.target.value)}
                    className="px-3 py-1.5 rounded-xl bg-white border text-xs font-bold"
                >
                    <option value="ALL">All Counters</option>
                    <option value="Counter A">Counter A</option>
                    <option value="Counter B">Counter B</option>
                </select>
            </div>

            {data && (
                <>
                    <div className="grid grid-cols-2 gap-2.5">
                        <div className="bg-white p-3.5 rounded-2xl border">
                            <div className="text-[11px] font-bold text-slate-500">Revenue</div>
                            <div className="text-xl font-extrabold text-slate-900">₹{data.revenue}</div>
                        </div>
                        <div className="bg-white p-3.5 rounded-2xl border">
                            <div className="text-[11px] font-bold text-slate-500">Confirmed Profit (FIFO)</div>
                            <div className="text-xl font-extrabold text-emerald-700">₹{data.confirmed_profit}</div>
                            <div className="text-[11px] text-amber-700 font-semibold">
                                Cost Pending: {data.cost_pending_items}
                            </div>
                        </div>
                        <div className="bg-white p-3.5 rounded-2xl border">
                            <div className="text-[11px] font-bold text-slate-500">UPI Verified vs Unverified</div>
                            <div className="text-sm font-extrabold text-slate-900">
                                ₹{data.upi_verified} vs <span className="text-red-700">₹{data.upi_unverified}</span>
                            </div>
                        </div>
                        <div className="bg-white p-3.5 rounded-2xl border">
                            <div className="text-[11px] font-bold text-slate-500">Rider Pending Handoff</div>
                            <div className="text-xl font-extrabold text-orange-700">
                                ₹{data.pending_rider_handoff}
                            </div>
                        </div>
                    </div>

                    <div className="bg-white rounded-2xl border p-3.5 space-y-2">
                        <div className="text-xs font-extrabold uppercase text-slate-600">
                            Product-Wise Profile (When · Qty · Counter)
                        </div>
                        {data.product_profile.map((row, idx) => (
                            <div key={idx} className="flex justify-between text-xs border-b pb-1.5">
                                <div>
                                    <span className="font-bold text-slate-900">{row.item_name}</span>{" "}
                                    <span className="text-slate-500">
                                        ({row.counter_name} · {row.bucket})
                                    </span>
                                </div>
                                <div className="font-extrabold text-teal-700">
                                    {row.qty_sold} · ₹{row.revenue}
                                </div>
                            </div>
                        ))}
                    </div>
                </>
            )}
        </div>
    );
}   