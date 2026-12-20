import { useEffect, useRef } from "react";
import { Html5Qrcode } from "html5-qrcode";
import { X } from "lucide-react";

interface Props {
    onDetected: (barcode: string) => void;
    onClose: () => void;
}

export default function BarcodeScannerModal({ onDetected, onClose }: Props) {
    const startedRef = useRef(false);

    useEffect(() => {
        if (startedRef.current) return;
        startedRef.current = true;

        const scanner = new Html5Qrcode("barcode-reader-box");
        scanner
            .start(
                { facingMode: "environment" },
                { fps: 10, qrbox: { width: 260, height: 150 } },
                (decodedText) => {
                    if (navigator.vibrate) navigator.vibrate(80);
                    scanner.stop().finally(() => onDetected(decodedText.trim()));
                },
                () => { }
            )
            .catch(() => { });

        return () => {
            if (scanner.isScanning) {
                scanner.stop().catch(() => { });
            }
        };
    }, [onDetected]);

    return (
        <div className="fixed inset-0 z-50 bg-black/90 flex flex-col items-center justify-center p-4">
            <div className="w-full max-w-sm bg-slate-900 rounded-2xl overflow-hidden border border-slate-700">
                <div className="flex items-center justify-between px-4 py-3 text-white border-b border-slate-800">
                    <span className="font-bold">Point Camera at Barcode</span>
                    <button onClick={onClose} className="p-1 rounded-lg bg-slate-800">
                        <X size={20} />
                    </button>
                </div>
                <div id="barcode-reader-box" className="w-full min-h-[260px]" />
                <p className="text-center text-xs text-slate-400 py-3">
                    Hold steady — scans automatically
                </p>
            </div>
        </div>
    );
}