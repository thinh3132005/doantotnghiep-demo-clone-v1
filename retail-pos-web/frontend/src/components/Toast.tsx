import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { CheckCircle2, AlertCircle, X } from "lucide-react";

type ToastType = "success" | "error";

interface ToastItem {
  id: number;
  type: ToastType;
  message: string;
}

interface ToastContextValue {
  showToast: (message: string, type?: ToastType) => void;
}

const MAX_TOASTS = 2;
const TOAST_DURATION_MS = 3500;

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const timersRef = useRef<Map<number, number>>(new Map());

  const dismissToast = useCallback((id: number) => {
    const t = timersRef.current.get(id);
    if (t !== undefined) {
      window.clearTimeout(t);
      timersRef.current.delete(id);
    }
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  useEffect(() => {
    const timers = timersRef.current;
    return () => {
      timers.forEach((timerId) => window.clearTimeout(timerId));
      timers.clear();
    };
  }, []);

  const showToast = useCallback(
    (message: string, type: ToastType = "success") => {
      const cleanMsg = message.trim();
      if (!cleanMsg) return;
      const id = Date.now() + Math.random();

      setToasts((prev) => {
        // Deduplicate identical active message and strictly keep at most MAX_TOASTS (2)
        const withoutDup = prev.filter((item) => {
          const isDup = item.message === cleanMsg && item.type === type;
          if (isDup) {
            const oldTimer = timersRef.current.get(item.id);
            if (oldTimer !== undefined) {
              window.clearTimeout(oldTimer);
              timersRef.current.delete(item.id);
            }
          }
          return !isDup;
        });

        const next = [...withoutDup, { id, type, message: cleanMsg }];
        if (next.length > MAX_TOASTS) {
          const evicted = next.slice(0, next.length - MAX_TOASTS);
          evicted.forEach((ev) => {
            const oldTimer = timersRef.current.get(ev.id);
            if (oldTimer !== undefined) {
              window.clearTimeout(oldTimer);
              timersRef.current.delete(ev.id);
            }
          });
          return next.slice(-MAX_TOASTS);
        }
        return next;
      });

      const timerId = window.setTimeout(() => {
        dismissToast(id);
      }, TOAST_DURATION_MS);
      timersRef.current.set(id, timerId);
    },
    [dismissToast]
  );

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-3 left-3 right-3 sm:left-auto sm:bottom-4 sm:right-4 z-[65] flex flex-col gap-2 sm:w-full sm:max-w-sm pointer-events-none"
      >
        {toasts.slice(-MAX_TOASTS).map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto w-full overflow-hidden flex items-start gap-2.5 px-3.5 py-2.5 rounded-xl shadow-lg border text-xs sm:text-sm font-medium leading-snug ${
              t.type === "success"
                ? "bg-emerald-950/95 text-emerald-50 border-emerald-800"
                : "bg-rose-950/95 text-rose-50 border-rose-800"
            }`}
          >
            {t.type === "success" ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
            ) : (
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
            )}
            <span className="flex-1 min-w-0 break-words line-clamp-3">{t.message}</span>
            <button
              type="button"
              aria-label="Đóng thông báo"
              onClick={() => dismissToast(t.id)}
              className="opacity-70 hover:opacity-100 shrink-0 p-0.5"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside ToastProvider");
  return ctx;
}
