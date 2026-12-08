import { useEffect, useRef } from "react";

export const PULL_REFRESH_EVENT = "retailpro:pull-refresh";

export interface PullRefreshDetail {
  promises: Promise<unknown>[];
}

/**
 * Trigger a coordinated refresh across all mounted live-sync views.
 * Returns true if at least one view handled the refresh.
 */
export async function triggerAppRefresh(): Promise<boolean> {
  const detail: PullRefreshDetail = { promises: [] };
  window.dispatchEvent(new CustomEvent<PullRefreshDetail>(PULL_REFRESH_EVENT, { detail }));
  if (detail.promises.length === 0) return false;
  await Promise.allSettled(detail.promises);
  return true;
}

/**
 * Keeps page data continuously synchronized with the backend:
 * - Polls every `intervalMs` while visible (non-overlapping, silent on transient errors)
 * - Syncs immediately on app foreground (`visibilitychange` / `focus`) and Wi-Fi reconnect (`online`)
 * - Responds to Pull-to-Refresh gesture (`retailpro:pull-refresh`)
 */
export function useLiveSync(
  syncFn: () => Promise<unknown> | void,
  intervalMs = 5000,
  enabled = true
): void {
  const fnRef = useRef(syncFn);
  fnRef.current = syncFn;
  const inflightRef = useRef(false);

  useEffect(() => {
    if (!enabled) return;

    const runSafe = async () => {
      if (inflightRef.current) return;
      inflightRef.current = true;
      try {
        await fnRef.current();
      } catch {
        // Silent background sync error — avoid spamming toasts on transient Wi-Fi hiccups
      } finally {
        inflightRef.current = false;
      }
    };

    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        void runSafe();
      }
    }, intervalMs);

    const onVisible = () => {
      if (document.visibilityState === "visible") {
        void runSafe();
      }
    };
    const onOnline = () => {
      void runSafe();
    };
    const onPullRefresh = (e: Event) => {
      const ce = e as CustomEvent<PullRefreshDetail>;
      const p = runSafe();
      if (ce.detail && Array.isArray(ce.detail.promises)) {
        ce.detail.promises.push(p);
      }
    };

    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("focus", onVisible);
    window.addEventListener("online", onOnline);
    window.addEventListener(PULL_REFRESH_EVENT, onPullRefresh);

    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("focus", onVisible);
      window.removeEventListener("online", onOnline);
      window.removeEventListener(PULL_REFRESH_EVENT, onPullRefresh);
    };
  }, [intervalMs, enabled]);
}
