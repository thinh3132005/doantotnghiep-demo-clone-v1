import React, { useEffect, useRef, useState } from "react";
import { RefreshCw, Check } from "lucide-react";
import { triggerAppRefresh } from "../utils/useLiveSync";

const PULL_THRESHOLD = 64;
const MAX_PULL = 110;

function hasScrolledAncestor(el: HTMLElement | null): boolean {
  let node: HTMLElement | null = el;
  while (node && node !== document.body && node !== document.documentElement) {
    // Ignore gestures started inside open modal overlays / dialogs
    const style = window.getComputedStyle(node);
    if (style.position === "fixed" && Number(style.zIndex || 0) >= 40) {
      return true;
    }
    const overflowY = style.overflowY;
    if ((overflowY === "auto" || overflowY === "scroll") && node.scrollTop > 1) {
      return true;
    }
    node = node.parentElement;
  }
  return window.scrollY > 1;
}

export function PullToRefreshOverlay() {
  const [pullY, setPullY] = useState(0);
  const [phase, setPhase] = useState<"idle" | "pulling" | "refreshing" | "done">("idle");

  const startYRef = useRef<number | null>(null);
  const startXRef = useRef<number | null>(null);
  const pullYRef = useRef(0);
  const phaseRef = useRef(phase);
  phaseRef.current = phase;

  useEffect(() => {
    const onTouchStart = (e: TouchEvent) => {
      if (phaseRef.current === "refreshing") return;
      if (e.touches.length !== 1) return;
      const target = e.target as HTMLElement | null;
      if (hasScrolledAncestor(target)) {
        startYRef.current = null;
        return;
      }
      startYRef.current = e.touches[0].clientY;
      startXRef.current = e.touches[0].clientX;
      pullYRef.current = 0;
    };

    const onTouchMove = (e: TouchEvent) => {
      if (startYRef.current === null || startXRef.current === null) return;
      if (phaseRef.current === "refreshing") return;

      const dy = e.touches[0].clientY - startYRef.current;
      const dx = Math.abs(e.touches[0].clientX - startXRef.current);

      // Cancel if user is swiping horizontally or scrolling down
      if (dy <= 0 || (pullYRef.current === 0 && dx > dy)) {
        if (pullYRef.current > 0) {
          pullYRef.current = 0;
          setPullY(0);
          setPhase("idle");
        }
        if (dy < -8) startYRef.current = null;
        return;
      }

      // Rubber-band resistance curve
      const damped = Math.min(MAX_PULL, Math.round(dy * 0.48));
      pullYRef.current = damped;
      setPullY(damped);
      setPhase("pulling");

      if (damped > 8 && e.cancelable) {
        e.preventDefault();
      }
    };

    const onTouchEnd = async () => {
      const dist = pullYRef.current;
      startYRef.current = null;
      startXRef.current = null;

      if (dist >= PULL_THRESHOLD && phaseRef.current === "pulling") {
        setPhase("refreshing");
        setPullY(PULL_THRESHOLD);
        try {
          const handled = await triggerAppRefresh();
          if (!handled) {
            window.location.reload();
            return;
          }
          setPhase("done");
          window.setTimeout(() => {
            pullYRef.current = 0;
            setPullY(0);
            setPhase("idle");
          }, 700);
        } catch {
          pullYRef.current = 0;
          setPullY(0);
          setPhase("idle");
        }
      } else if (dist > 0) {
        pullYRef.current = 0;
        setPullY(0);
        setPhase("idle");
      }
    };

    window.addEventListener("touchstart", onTouchStart, { passive: true });
    window.addEventListener("touchmove", onTouchMove, { passive: false });
    window.addEventListener("touchend", onTouchEnd, { passive: true });
    window.addEventListener("touchcancel", onTouchEnd, { passive: true });

    return () => {
      window.removeEventListener("touchstart", onTouchStart);
      window.removeEventListener("touchmove", onTouchMove);
      window.removeEventListener("touchend", onTouchEnd);
      window.removeEventListener("touchcancel", onTouchEnd);
    };
  }, []);

  if (phase === "idle" && pullY === 0) return null;

  const ready = pullY >= PULL_THRESHOLD;
  const translateY = Math.max(-44, pullY - 44);

  return (
    <div
      className="fixed top-0 left-0 right-0 z-[70] pointer-events-none flex justify-center"
      style={{
        transform: `translateY(${translateY}px)`,
        transition: phase === "pulling" ? "none" : "transform 220ms cubic-bezier(0.22, 1, 0.36, 1)",
      }}
    >
      <div
        className={`inline-flex items-center gap-2 px-4 py-2 rounded-full shadow-lg border text-xs font-semibold backdrop-blur-md transition-colors ${
          phase === "done"
            ? "bg-emerald-600 text-white border-emerald-500"
            : ready || phase === "refreshing"
            ? "bg-teal-700 text-white border-teal-600"
            : "bg-white/95 text-slate-700 border-slate-200"
        }`}
      >
        {phase === "done" ? (
          <>
            <Check className="w-4 h-4" />
            <span>Đã đồng bộ dữ liệu mới nhất</span>
          </>
        ) : (
          <>
            <RefreshCw
              className={`w-4 h-4 ${phase === "refreshing" ? "animate-spin" : ""}`}
              style={
                phase === "pulling"
                  ? { transform: `rotate(${Math.min(360, pullY * 4)}deg)` }
                  : undefined
              }
            />
            <span>
              {phase === "refreshing"
                ? "Đang đồng bộ dữ liệu..."
                : ready
                ? "Thả ra để làm mới (F5)"
                : "Kéo xuống để làm mới"}
            </span>
          </>
        )}
      </div>
    </div>
  );
}
