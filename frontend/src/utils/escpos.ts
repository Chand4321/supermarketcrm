export interface ReceiptLine {
    name: string;
    qtyLabel: string;
    amount: string;
}

export function buildEscPosReceipt(opts: {
    storeName: string;
    billNumber: string;
    counter: string;
    items: ReceiptLine[];
    mrpSavings: string;
    total: string;
    isDuplicate: boolean;
    reprintCount: number;
}): Uint8Array {
    const enc = new TextEncoder();
    const lines: string[] = [
        "\x1B\x40", // INIT
        "\x1B\x61\x01", // CENTER
        opts.isDuplicate ? `*** DUPLICATE (#${opts.reprintCount}) ***\n` : "",
        `${opts.storeName}\n`,
        `Bill: ${opts.billNumber} | ${opts.counter}\n`,
        "--------------------------------\n",
        "\x1B\x61\x00", // LEFT
        ...opts.items.map((i) => `${i.name.slice(0, 20)} ${i.qtyLabel} Rs.${i.amount}\n`),
        "--------------------------------\n",
        `You Saved: Rs.${opts.mrpSavings}\n`,
        `TOTAL:     Rs.${opts.total}\n`,
        opts.isDuplicate ? "DUPLICATE COPY - AUDITED\n" : "Thank you! Visit again.\n",
        "\n\n\n",
    ];
    return enc.encode(lines.join(""));
}