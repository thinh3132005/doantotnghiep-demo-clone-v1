import React, { useCallback, useEffect, useId, useRef, useState } from "react";
import {
  Camera,
  ImageUp,
  Keyboard,
  RefreshCw,
  ScanBarcode,
  CheckCircle2,
  AlertCircle,
  X,
} from "lucide-react";
import { Html5Qrcode, Html5QrcodeSupportedFormats } from "html5-qrcode";

const SUPPORTED_FORMATS = [
  Html5QrcodeSupportedFormats.EAN_13,
  Html5QrcodeSupportedFormats.EAN_8,
  Html5QrcodeSupportedFormats.UPC_A,
  Html5QrcodeSupportedFormats.UPC_E,
  Html5QrcodeSupportedFormats.CODE_128,
  Html5QrcodeSupportedFormats.CODE_39,
  Html5QrcodeSupportedFormats.ITF,
  Html5QrcodeSupportedFormats.QR_CODE,
];

export interface ScanFeedback {
  code: string;
  ok: boolean;
  message: string;
}

interface BarcodeScannerModalProps {
  open: boolean;
  onClose: () => void;
  /**
   * Called whenever a barcode is decoded.
   * Return ScanFeedback (or Promise<ScanFeedback>) to display live status in continuous mode.
   */
  onDetected: (code: string) => ScanFeedback | Promise<ScanFeedback> | void;
  /**
   * - true (POS counter): keeps camera open so cashier can scan multiple items in a row
   * - false (Product form / search): closes modal automatically after first valid scan
   */
  continuous?: boolean;
  title?: string;
  subtitle?: string;
}

type ScanTab = "camera" | "image";

export function BarcodeScannerModal({
  open,
  onClose,
  onDetected,
  continuous = false,
  title = "Quét mã vạch sản phẩm",
  subtitle = "Hỗ trợ EAN-13, EAN-8, UPC, Code 128, Code 39 và QR Code",
}: BarcodeScannerModalProps) {
  const uid = useId().replace(/:/g, "");
  const cameraRegionId = `rp-cam-${uid}`;
  const fileRegionId = `rp-file-${uid}`;

  const [tab, setTab] = useState<ScanTab>("camera");
  const [cameras, setCameras] = useState<Array<{ id: string; label: string }>>([]);
  const [selectedCamId, setSelectedCamId] = useState<string>("");
  const [camStatus, setCamStatus] = useState<"idle" | "starting" | "running" | "error">("idle");
  const [camError, setCamError] = useState<string>("");
  const [manualCode, setManualCode] = useState("");
  const [fileScanning, setFileScanning] = useState(false);
  const [lastFeedback, setLastFeedback] = useState<ScanFeedback | null>(null);
  const [scanHistory, setScanHistory] = useState<ScanFeedback[]>([]);

  const scannerRef = useRef<Html5Qrcode | null>(null);
  const runningRef = useRef(false);
  const lastCodeRef = useRef<{ code: string; at: number }>({ code: "", at: 0 });
  const onDetectedRef = useRef(onDetected);
  onDetectedRef.current = onDetected;
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const fileInputRef = useRef<HTMLInputElement>(null);

  const stopCamera = useCallback(async () => {
    const inst = scannerRef.current;
    if (!inst) return;
    if (runningRef.current) {
      try {
        await inst.stop();
      } catch {
        // Ignore if already stopped
      }
      runningRef.current = false;
    }
    try {
      inst.clear();
    } catch {
      // Ignore DOM cleanup error
    }
    scannerRef.current = null;
    setCamStatus("idle");
  }, []);

  const handleDecoded = useCallback(
    async (rawText: string) => {
      const code = rawText.trim();
      if (!code) return;
      const now = Date.now();
      // Cooldown so the same barcode held in front of camera doesn't fire 10x/sec
      if (lastCodeRef.current.code === code && now - lastCodeRef.current.at < 1500) {
        return;
      }
      lastCodeRef.current = { code, at: now };

      const fb = await onDetectedRef.current(code);
      if (fb) {
        setLastFeedback(fb);
        setScanHistory((prev) => [fb, ...prev].slice(0, 5));
      } else {
        const generic: ScanFeedback = { code, ok: true, message: `Đã đọc mã: ${code}` };
        setLastFeedback(generic);
        setScanHistory((prev) => [generic, ...prev].slice(0, 5));
      }

      if (!continuous) {
        await stopCamera();
        onCloseRef.current();
      }
    },
    [continuous, stopCamera]
  );

  const startCamera = useCallback(
    async (deviceId?: string) => {
      await stopCamera();
      setCamError("");
      setCamStatus("starting");

      // Wait one animation frame for region div to mount
      await new Promise((r) => requestAnimationFrame(r));
      const el = document.getElementById(cameraRegionId);
      if (!el) {
        setCamStatus("error");
        setCamError("Không tìm thấy khung hiển thị camera.");
        return;
      }

      try {
        let camList = cameras;
        if (camList.length === 0) {
          try {
            const devices = await Html5Qrcode.getCameras();
            camList = devices.map((d, i) => ({
              id: d.id,
              label: d.label || `Camera ${i + 1}`,
            }));
            setCameras(camList);
          } catch {
            // Will still try facingMode: environment fallback
          }
        }

        const chosen = deviceId || selectedCamId || "";

        const html5Qr = new Html5Qrcode(cameraRegionId, {
          formatsToSupport: SUPPORTED_FORMATS,
          useBarCodeDetectorIfSupported: true,
          verbose: false,
        });
        scannerRef.current = html5Qr;

        const config = {
          fps: 15,
          qrbox: (viewfinderWidth: number, viewfinderHeight: number) => ({
            width: Math.max(200, Math.min(340, Math.floor(viewfinderWidth * 0.85))),
            height: Math.max(110, Math.min(200, Math.floor(viewfinderHeight * 0.45))),
          }),
          videoConstraints: chosen
            ? { deviceId: { exact: chosen }, width: { ideal: 1280 }, height: { ideal: 720 } }
            : { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
        };

        await html5Qr.start(
          chosen ? { deviceId: { exact: chosen } } : { facingMode: "environment" },
          config,
          (decodedText) => {
            void handleDecoded(decodedText);
          },
          () => {
            // Per-frame scan miss — intentionally ignored
          }
        );

        runningRef.current = true;
        setCamStatus("running");
      } catch (err) {
        runningRef.current = false;
        setCamStatus("error");
        const msg = err instanceof Error ? err.message : String(err);
        if (/NotAllowedError|Permission/i.test(msg)) {
          setCamError(
            "Trình duyệt chưa được cấp quyền truy cập Camera. Vui lòng bấm Cho phép (Allow) hoặc chuyển sang tab \"Quét từ ảnh\"."
          );
        } else if (/NotFoundError|no camera|DevicesNotFound/i.test(msg)) {
          setCamError(
            "Không tìm thấy Webcam/Camera trên thiết bị này. Bạn có thể dùng tab \"Quét từ ảnh\" hoặc máy quét mã vạch USB."
          );
        } else {
          setCamError(
            "Không thể khởi động Camera lúc này. Hãy thử chọn camera khác hoặc chuyển sang tab \"Quét từ ảnh\"."
          );
        }
      }
    },
    [cameraRegionId, cameras, handleDecoded, selectedCamId, stopCamera]
  );

  // Lifecycle: open/close + tab switch
  useEffect(() => {
    if (!open) {
      void stopCamera();
      setLastFeedback(null);
      setScanHistory([]);
      setManualCode("");
      return;
    }

    if (tab === "camera") {
      void startCamera();
    } else {
      void stopCamera();
    }

    return () => {
      void stopCamera();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, tab]);

  // Escape key closes modal
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    setFileScanning(true);
    setCamError("");
    try {
      const fileScanner = new Html5Qrcode(fileRegionId, {
        formatsToSupport: SUPPORTED_FORMATS,
        useBarCodeDetectorIfSupported: true,
        verbose: false,
      });
      const decoded = await fileScanner.scanFile(file, false);
      try {
        fileScanner.clear();
      } catch {
        // ignore
      }
      // Reset cooldown so explicit image upload always triggers
      lastCodeRef.current = { code: "", at: 0 };
      await handleDecoded(decoded);
    } catch {
      const failFb: ScanFeedback = {
        code: file.name,
        ok: false,
        message: "Không nhận diện được mã vạch trong ảnh. Hãy chọn ảnh rõ nét và đủ độ tương phản.",
      };
      setLastFeedback(failFb);
    } finally {
      setFileScanning(false);
    }
  };

  const handleManualSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = manualCode.trim();
    if (!trimmed) return;
    lastCodeRef.current = { code: "", at: 0 };
    void handleDecoded(trimmed);
    setManualCode("");
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg max-h-[92vh] flex flex-col overflow-hidden border border-slate-200">
        {/* Header */}
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-teal-50 text-teal-700 flex items-center justify-center shrink-0">
              <ScanBarcode className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 leading-tight">{title}</h3>
              <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Mode Tabs */}
        <div className="px-5 pt-3 flex items-center gap-2 bg-slate-50 border-b border-slate-200">
          <button
            type="button"
            onClick={() => setTab("camera")}
            className={`inline-flex items-center gap-2 px-3.5 py-2 text-xs font-semibold border-b-2 transition ${
              tab === "camera"
                ? "border-teal-700 text-teal-800"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Camera className="w-4 h-4" />
            Quét bằng Camera
          </button>
          <button
            type="button"
            onClick={() => setTab("image")}
            className={`inline-flex items-center gap-2 px-3.5 py-2 text-xs font-semibold border-b-2 transition ${
              tab === "image"
                ? "border-teal-700 text-teal-800"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <ImageUp className="w-4 h-4" />
            Quét từ ảnh mã vạch
          </button>
        </div>

        {/* Body */}
        <div className="p-5 overflow-y-auto space-y-4">
          {tab === "camera" ? (
            <div className="space-y-3">
              {cameras.length > 1 && (
                <div className="flex items-center gap-2">
                  <select
                    value={selectedCamId}
                    onChange={(e) => {
                      const nextId = e.target.value;
                      setSelectedCamId(nextId);
                      void startCamera(nextId);
                    }}
                    className="flex-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs bg-white text-slate-700"
                  >
                    {cameras.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => void startCamera(selectedCamId)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    Tải lại
                  </button>
                </div>
              )}

              <div className="relative rounded-2xl overflow-hidden bg-slate-950 border border-slate-800 min-h-[240px] flex items-center justify-center">
                <div id={cameraRegionId} className="w-full" />
                {camStatus === "starting" && (
                  <div className="absolute inset-0 flex flex-col items-center justify-center bg-slate-950/85 text-slate-200 text-xs gap-2">
                    <RefreshCw className="w-5 h-5 animate-spin text-teal-400" />
                    <span>Đang mở Camera...</span>
                  </div>
                )}
                {camStatus === "error" && (
                  <div className="absolute inset-0 flex flex-col items-center justify-center p-5 text-center bg-slate-950/95 text-slate-200 space-y-3">
                    <AlertCircle className="w-8 h-8 text-amber-400" />
                    <p className="text-xs leading-relaxed text-slate-300 max-w-sm">{camError}</p>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => void startCamera()}
                        className="px-3.5 py-1.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white text-xs font-semibold"
                      >
                        Thử lại Camera
                      </button>
                      <button
                        type="button"
                        onClick={() => setTab("image")}
                        className="px-3.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-semibold"
                      >
                        Quét từ ảnh
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {camStatus === "running" && (
                <p className="text-[11px] text-slate-500 text-center">
                  Đưa mã vạch vào giữa khung hình sáng để nhận diện tự động
                  {continuous ? " (chế độ quét liên tục nhiều sản phẩm)" : ""}.
                </p>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                onChange={handleFileChange}
                className="hidden"
              />
              <button
                type="button"
                disabled={fileScanning}
                onClick={() => fileInputRef.current?.click()}
                className="w-full py-10 px-6 rounded-2xl border-2 border-dashed border-slate-300 hover:border-teal-600 hover:bg-teal-50/40 transition flex flex-col items-center justify-center gap-2.5 text-center"
              >
                <div className="w-12 h-12 rounded-2xl bg-teal-50 text-teal-700 flex items-center justify-center">
                  <ImageUp className="w-6 h-6" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-slate-800">
                    {fileScanning ? "Đang giải mã vạch..." : "Chọn ảnh mã vạch từ máy tính"}
                  </p>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Hỗ trợ PNG, JPG, WebP (có thể dùng ảnh tem tải từ mục Hàng hóa)
                  </p>
                </div>
              </button>
            </div>
          )}

          {/* Hidden scratch container for Html5Qrcode.scanFile */}
          <div id={fileRegionId} className="hidden" />

          {/* Live feedback banner */}
          {lastFeedback && (
            <div
              className={`px-3.5 py-2.5 rounded-xl border text-xs flex items-start gap-2 ${
                lastFeedback.ok
                  ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                  : "bg-rose-50 border-rose-200 text-rose-700"
              }`}
            >
              {lastFeedback.ok ? (
                <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-600" />
              ) : (
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
              )}
              <div className="min-w-0">
                <p className="font-semibold">{lastFeedback.message}</p>
                <p className="text-[11px] opacity-80 tabular-nums mt-0.5">Mã: {lastFeedback.code}</p>
              </div>
            </div>
          )}

          {/* Recent scan history in continuous mode */}
          {continuous && scanHistory.length > 1 && (
            <div className="bg-slate-50 rounded-xl border border-slate-200 p-2.5 space-y-1">
              <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wide">
                Vừa quét ({scanHistory.length})
              </p>
              <div className="space-y-1 max-h-24 overflow-y-auto">
                {scanHistory.map((item, idx) => (
                  <div
                    key={`${item.code}-${idx}`}
                    className="flex items-center justify-between text-xs px-2 py-1 rounded-lg bg-white border border-slate-100"
                  >
                    <span className="truncate font-medium text-slate-700">{item.message}</span>
                    <span
                      className={`text-[10px] font-mono ml-2 shrink-0 ${
                        item.ok ? "text-teal-700" : "text-rose-600"
                      }`}
                    >
                      {item.code}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Manual input / USB gun fallback */}
          <form onSubmit={handleManualSubmit} className="pt-2 border-t border-slate-200">
            <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-600 mb-1.5">
              <Keyboard className="w-3.5 h-3.5 text-slate-400" />
              Hoặc nhập / bắn trực tiếp bằng súng quét USB:
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={manualCode}
                onChange={(e) => setManualCode(e.target.value)}
                placeholder="Nhập mã vạch (VD: 893...) rồi nhấn Enter"
                className="flex-1 px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600/20 focus:border-teal-600"
              />
              <button
                type="submit"
                className="px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-xs font-semibold shrink-0"
              >
                Áp dụng
              </button>
            </div>
          </form>
        </div>

        {/* Footer */}
        <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex items-center justify-between">
          <span className="text-[11px] text-slate-500">
            {continuous ? "Nhấn Xong khi đã quét hết giỏ hàng" : "Tự đóng ngay sau khi nhận mã"}
          </span>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
          >
            {continuous ? "Xong" : "Đóng"}
          </button>
        </div>
      </div>
    </div>
  );
}
