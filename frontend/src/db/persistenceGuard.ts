import { db } from "./localDb";

export async function requestStoragePersistence(): Promise<boolean> {
    if (navigator.storage && navigator.storage.persist) {
        return navigator.storage.persist();
    }
    return false;
}

export async function getOutboxCount(): Promise<number> {
    return db.outbox.count();
}

export async function safeOutboxAdd(type: string, payload: Record<string, unknown>): Promise<void> {
    try {
        await db.outbox.add({ type: type as any, payload, created_at: new Date().toISOString() });
    } catch (err: any) {
        if (err?.name === "QuotaExceededError") {
            throw new Error("Device storage full — sync pending bills before adding more items.");
        }
        throw err;
    }
}

export function bindBeforeUnloadOutboxGuard(getCount: () => number): () => void {
    const handler = (e: BeforeUnloadEvent) => {
        if (getCount() > 0) {
            e.preventDefault();
            e.returnValue = "Unsynced bills on device.";
        }
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
}                           