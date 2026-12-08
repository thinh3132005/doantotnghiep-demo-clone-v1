import { useEffect, useRef } from "react";

/**
 * Play a crisp Web Audio beep when scanning a barcode.
 * - ok=true: classic POS high-pitched single beep
 * - ok=false: short low double-beep for unknown/out-of-stock barcode
 */
export function playScanBeep(ok = true): void {
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const now = ctx.currentTime;

    const tone = (freq: number, start: number, dur: number, gainVal: number) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = ok ? "sine" : "triangle";
      osc.frequency.setValueAtTime(freq, start);
      gain.gain.setValueAtTime(gainVal, start);
      gain.gain.exponentialRampToValueAtTime(0.001, start + dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(start);
      osc.stop(start + dur);
    };

    if (ok) {
      tone(1680, now, 0.11, 0.16);
    } else {
      tone(340, now, 0.11, 0.16);
      tone(280, now + 0.13, 0.14, 0.16);
    }

    window.setTimeout(() => {
      void ctx.close().catch(() => {});
    }, 450);
  } catch {
    // Ignore audio context autoplay restrictions
  }
}

/**
 * Compute valid EAN-13 check digit for 12 numeric digits.
 */
export function computeEan13CheckDigit(first12: string): string {
  let sum = 0;
  for (let i = 0; i < 12; i++) {
    const d = Number(first12[i]);
    sum += i % 2 === 0 ? d : d * 3;
  }
  return String((10 - (sum % 10)) % 10);
}

/**
 * Check whether a string is a mathematically valid 13-digit EAN-13 barcode.
 */
export function isValidEan13(code: string): boolean {
  const clean = code.trim();
  if (!/^\d{13}$/.test(clean)) return false;
  return computeEan13CheckDigit(clean.slice(0, 12)) === clean[12];
}

/**
 * Generate a valid GS1 Vietnam (893) EAN-13 barcode.
 */
export function generateVietnamEan13(): string {
  let body = "893";
  for (let i = 0; i < 9; i++) {
    body += String(Math.floor(Math.random() * 10));
  }
  return body + computeEan13CheckDigit(body);
}

/**
 * Global keyboard-wedge listener for physical USB / Bluetooth HID barcode scanners.
 * Hardware scanners type characters rapidly (< 65ms gap) and terminate with Enter.
 * Safely ignores normal typing inside focused inputs/textareas/selects.
 */
export function useUsbBarcodeScanner(
  onScan: (code: string) => void,
  enabled: boolean
): void {
  const onScanRef = useRef(onScan);
  onScanRef.current = onScan;

  useEffect(() => {
    if (!enabled) return;

    let buffer = "";
    let lastTime = 0;

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.altKey || e.metaKey) return;

      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toUpperCase();
      if (
        tag === "INPUT" ||
        tag === "TEXTAREA" ||
        tag === "SELECT" ||
        target?.isContentEditable
      ) {
        return;
      }

      const now = Date.now();
      if (now - lastTime > 85) {
        buffer = "";
      }
      lastTime = now;

      if (e.key === "Enter") {
        const code = buffer.trim();
        buffer = "";
        if (code.length >= 4) {
          e.preventDefault();
          onScanRef.current(code);
        }
        return;
      }

      if (e.key.length === 1) {
        buffer += e.key;
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [enabled]);
}
