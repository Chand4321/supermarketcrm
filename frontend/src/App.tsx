import { useEffect, useState } from "react";
import { ShoppingCart, PackagePlus, BarChart3, Store, LogOut } from "lucide-react";
import { clearSession, getSession, saveSession, type SessionData } from "./api/client";
import { requestStoragePersistence, getOutboxCount, bindBeforeUnloadOutboxGuard } from "./db/persistenceGuard";
import LoginScreen from "./components/LoginScreen";
import PosBilling from "./components/PosBilling";
import ProductLogger from "./components/ProductLogger";
import OwnerAnalyticsDashboard from "./components/OwnerAnalyticsDashboard";
import OwnerSettings from "./components/OwnerSettings";

type Tab = "pos" | "logger" | "analytics" | "store";

export default function App() {
  const [session, setSession] = useState<SessionData | null>(() => getSession());
  const [tab, setTab] = useState<Tab>("pos");
  const [counterName, setCounterName] = useState<"Counter A" | "Counter B">("Counter A");
  const [unsynced, setUnsynced] = useState(0);

  useEffect(() => {
    void requestStoragePersistence();
    const refresh = () => void getOutboxCount().then(setUnsynced);
    refresh();
    const unbind = bindBeforeUnloadOutboxGuard(() => unsynced);
    const id = window.setInterval(refresh, 4000);
    return () => {
      unbind();
      window.clearInterval(id);
    };
  }, [unsynced]);

  if (!session) {
    return (
      <LoginScreen
        onLoggedIn={(s) => {
          saveSession(s);
          setSession(s);
        }}
      />
    );
  }

  const isOwner = session.staff.role === "OWNER" || session.staff.role === "MANAGER";

  const handleStoreUpdated = (updatedStore: SessionData["store"]) => {
    const next: SessionData = { ...session, store: updatedStore };
    saveSession(next);
    setSession(next);
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="sticky top-0 z-20 bg-white border-b px-4 py-2.5 flex items-center justify-between">
        <div>
          <div className="text-sm font-black text-slate-900">{session.store.name}</div>
          <div className="text-[11px] text-slate-500">
            {session.staff.staff_code} · {session.staff.role}
            {unsynced > 0 && (
              <span className="ml-2 px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 font-bold">
                Unsynced bills on device: {unsynced}
              </span>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={counterName}
            onChange={(e) => setCounterName(e.target.value as "Counter A" | "Counter B")}
            className="text-xs font-bold border rounded-lg px-2 py-1 bg-white"
          >
            <option value="Counter A">Counter A</option>
            <option value="Counter B">Counter B</option>
          </select>
          <button
            type="button"
            onClick={() => {
              if (unsynced > 0) {
                window.alert("Unsynced bills on device — sync before logging out/clearing.");
                return;
              }
              clearSession();
              setSession(null);
            }}
            className="p-2 rounded-lg bg-slate-100 text-slate-700"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </header>

      <main className="max-w-3xl mx-auto p-3">
        {tab === "pos" && (
          <PosBilling
            counterName={counterName}
            role={session.staff.role}
            storeName={session.store.name}
          />
        )}
        {tab === "logger" && <ProductLogger />}
        {tab === "analytics" && isOwner && <OwnerAnalyticsDashboard />}
        {tab === "store" && isOwner && (
          <OwnerSettings
            mode="store"
            store={session.store}
            onStoreUpdated={handleStoreUpdated}
          />
        )}
      </main>

      <nav className="fixed bottom-0 inset-x-0 bg-white border-t grid grid-cols-4 py-1.5">
        <button
          type="button"
          onClick={() => setTab("pos")}
          className={`flex flex-col items-center text-[11px] font-bold ${tab === "pos" ? "text-teal-700" : "text-slate-500"
            }`}
        >
          <ShoppingCart className="w-4 h-4" /> POS
        </button>
        <button
          type="button"
          onClick={() => setTab("logger")}
          className={`flex flex-col items-center text-[11px] font-bold ${tab === "logger" ? "text-teal-700" : "text-slate-500"
            }`}
        >
          <PackagePlus className="w-4 h-4" /> Logger
        </button>
        {isOwner && (
          <button
            type="button"
            onClick={() => setTab("analytics")}
            className={`flex flex-col items-center text-[11px] font-bold ${tab === "analytics" ? "text-teal-700" : "text-slate-500"
              }`}
          >
            <BarChart3 className="w-4 h-4" /> Stats
          </button>
        )}
        {isOwner && (
          <button
            type="button"
            onClick={() => setTab("store")}
            className={`flex flex-col items-center text-[11px] font-bold ${tab === "store" ? "text-teal-700" : "text-slate-500"
              }`}
          >
            <Store className="w-4 h-4" /> Store
          </button>
        )}
      </nav>
    </div>
  );
}
