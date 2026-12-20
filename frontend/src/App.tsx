import { useState } from "react";
import { PackagePlus, Store, Users, LogOut } from "lucide-react";
import { clearSession, getSession, saveSession, type SessionData } from "./api/client";
import LoginScreen from "./components/LoginScreen";
import ProductLogger from "./components/ProductLogger";
import OwnerSettings from "./components/OwnerSettings";

export default function App() {
  const [session, setSession] = useState<SessionData | null>(() => getSession());
  const [tab, setTab] = useState<"products" | "store" | "staff">("products");

  if (!session) {
    return <LoginScreen onLoggedIn={setSession} />;
  }

  const isOwner = session.staff.role === "OWNER";

  function handleLogout() {
    clearSession();
    setSession(null);
  }

  return (
    <div className="min-h-screen max-w-md mx-auto bg-slate-50 flex flex-col">
      {/* Personalized Store Header */}
      <header className="sticky top-0 z-20 bg-teal-800 text-white px-4 py-3 flex items-center justify-between shadow">
        <div>
          <h1 className="font-bold text-base leading-tight">{session.store.name}</h1>
          <p className="text-[11px] text-teal-200">
            {session.staff.name} ({session.staff.role}) • {session.store.store_code}
          </p>
        </div>
        <button onClick={handleLogout} className="p-2 rounded-xl bg-teal-900/60" title="Logout">
          <LogOut size={18} />
        </button>
      </header>

      {/* Active Screen */}
      <main className="flex-1 p-3">
        {tab === "products" && <ProductLogger />}
        {tab === "store" && isOwner && (
          <OwnerSettings
            mode="store"
            store={session.store}
            onStoreUpdated={(updatedStore) => {
              const next = { ...session, store: updatedStore };
              saveSession(next);
              setSession(next);
            }}
          />
        )}
        {tab === "staff" && isOwner && (
          <OwnerSettings
            mode="staff"
            store={session.store}
            onStoreUpdated={() => { }}
          />
        )}
      </main>

      {/* Bottom Navigation */}
      <nav className="fixed bottom-0 left-0 right-0 max-w-md mx-auto bg-white border-t border-slate-200 flex justify-around py-2 z-20">
        <button
          onClick={() => setTab("products")}
          className={`flex flex-col items-center text-xs font-bold px-4 py-1 ${tab === "products" ? "text-teal-700" : "text-slate-400"
            }`}
        >
          <PackagePlus size={22} />
          Log Products
        </button>
        {isOwner && (
          <>
            <button
              onClick={() => setTab("store")}
              className={`flex flex-col items-center text-xs font-bold px-4 py-1 ${tab === "store" ? "text-teal-700" : "text-slate-400"
                }`}
            >
              <Store size={22} />
              My Store
            </button>
            <button
              onClick={() => setTab("staff")}
              className={`flex flex-col items-center text-xs font-bold px-4 py-1 ${tab === "staff" ? "text-teal-700" : "text-slate-400"
                }`}
            >
              <Users size={22} />
              Staff
            </button>
          </>
        )}
      </nav>
    </div>
  );
}