import Dexie, { type Table } from "dexie";

export interface LocalProduct {
    id: string;
    name: string;
    brand: string;
    category: string;
    aliases: string;
    barcode: string;
    unit_type: string;
    pack_size_label: string;
    is_loose: boolean;
    is_pouch_staple: boolean;
    pouch_code: string;
    pouch_color: string;
    pouch_weights_g: number[];
    purchase_cost?: string;
    mrp: string;
    store_price: string;
    current_stock: string;
    version: number;
    updated_at: string;
    pending_sync?: boolean;
    pending_delete?: boolean;
}

export interface OutboxItem {
    id?: number;
    type: "PRODUCT_CREATE";
    payload: Record<string, unknown>;
    created_at: string;
}

class KiranaDB extends Dexie {
    products!: Table<LocalProduct, string>;
    outbox!: Table<OutboxItem, number>;

    constructor() {
        super("KiranaSmartDB");
        this.version(1).stores({
            products: "id, barcode, name, pouch_code, updated_at",
            outbox: "++id, type, created_at",
        });
    }
}

export const db = new KiranaDB();

