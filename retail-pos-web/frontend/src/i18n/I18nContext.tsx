import React, { createContext, useContext, useEffect, useState } from "react";
import { translatePosText, type Locale } from "./posDict";
import { resolveApiUrl } from "../api/client";

interface I18nContextValue {
  locale: Locale;
  setLocale: (loc: Locale) => void;
  t: (viText: string) => string;
}

const STORAGE_KEY = "retailpro_locale";
const GTRANS_CACHE_KEY = "retailpro_gtrans_vi_en_v1";

const I18nContext = createContext<I18nContextValue | undefined>(undefined);

const originalTextMap = new WeakMap<Text, string>();
const originalAttrMap = new WeakMap<Element, Record<string, string>>();
const SYNC_ATTRS = ["placeholder", "title", "aria-label"] as const;

const VI_DIACRITIC_RE =
  /[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]/i;
const SKIP_VALUE_RE = /^[\d\s.,:%/+\-–—()[\]•·$₫]+$|^https?:\/\/|^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const remoteCache = new Map<string, string>();
const inflightSet = new Set<string>();
const queuedSet = new Set<string>();
let batchTimer: number | null = null;
let activeLocaleRef: Locale = "vi";

try {
  const raw = localStorage.getItem(GTRANS_CACHE_KEY);
  if (raw) {
    const parsed = JSON.parse(raw) as Record<string, string>;
    if (parsed && typeof parsed === "object") {
      for (const [k, v] of Object.entries(parsed)) {
        if (typeof v === "string" && v.trim()) remoteCache.set(k, v);
      }
    }
  }
} catch {
  // Ignore malformed storage
}

function persistCache() {
  try {
    const entries = Array.from(remoteCache.entries());
    const trimmed = entries.length > 1500 ? entries.slice(-1500) : entries;
    localStorage.setItem(GTRANS_CACHE_KEY, JSON.stringify(Object.fromEntries(trimmed)));
  } catch {
    // Ignore storage quota errors
  }
}

function needsRemoteTranslation(text: string): boolean {
  const t = text.trim();
  if (!t || t.length > 500) return false;
  if (SKIP_VALUE_RE.test(t)) return false;
  return VI_DIACRITIC_RE.test(t);
}

function resolveEnglish(orig: string): { text: string; needsRemote: boolean } {
  const trimmed = orig.trim();
  if (!trimmed) return { text: orig, needsRemote: false };

  const dictVal = translatePosText(orig, "en");
  if (dictVal !== orig && !VI_DIACRITIC_RE.test(dictVal)) {
    return { text: dictVal, needsRemote: false };
  }

  const cached = remoteCache.get(trimmed);
  if (cached) {
    return { text: orig.replace(trimmed, cached), needsRemote: false };
  }

  if (needsRemoteTranslation(trimmed)) {
    return { text: dictVal, needsRemote: true };
  }

  return { text: dictVal, needsRemote: false };
}

function scheduleRemoteBatch() {
  if (batchTimer !== null || queuedSet.size === 0) return;
  batchTimer = window.setTimeout(async () => {
    batchTimer = null;
    if (activeLocaleRef !== "en" || queuedSet.size === 0) {
      queuedSet.clear();
      return;
    }

    const batch = Array.from(queuedSet).slice(0, 80);
    batch.forEach((item) => {
      queuedSet.delete(item);
      inflightSet.add(item);
    });

    try {
      const resp = await fetch(resolveApiUrl("/api/translate"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ texts: batch, source: "vi", target: "en" }),
      });
      if (resp.ok) {
        const data = (await resp.json()) as { translations?: Record<string, string> };
        const map = data?.translations || {};
        let updated = false;
        for (const [src, dst] of Object.entries(map)) {
          if (typeof dst === "string" && dst.trim()) {
            remoteCache.set(src, dst.trim());
            updated = true;
          }
        }
        if (updated) {
          persistCache();
          if (activeLocaleRef === "en") {
            const root = document.getElementById("root") || document.body;
            if (root) syncSubtree(root, "en");
          }
        }
      }
    } catch {
      // Keep dictionary fallback
    } finally {
      batch.forEach((item) => inflightSet.delete(item));
      if (queuedSet.size > 0 && activeLocaleRef === "en") {
        scheduleRemoteBatch();
      }
    }
  }, 35);
}

function enqueueRemote(text: string) {
  const trimmed = text.trim();
  if (!trimmed || remoteCache.has(trimmed) || inflightSet.has(trimmed) || queuedSet.has(trimmed)) {
    return;
  }
  queuedSet.add(trimmed);
  scheduleRemoteBatch();
}

function shouldSkipElement(el: Element | null): boolean {
  let curr: Element | null = el;
  while (curr) {
    const tag = curr.tagName;
    if (
      tag === "SCRIPT" ||
      tag === "STYLE" ||
      tag === "CODE" ||
      tag === "PRE" ||
      tag === "TEXTAREA" ||
      tag === "NOSCRIPT" ||
      curr.getAttribute("data-no-i18n") === "true"
    ) {
      return true;
    }
    curr = curr.parentElement;
  }
  return false;
}

function syncTextNode(node: Text, locale: Locale) {
  if (shouldSkipElement(node.parentElement)) return;
  const current = node.nodeValue ?? "";
  if (!current.trim()) return;

  if (locale === "en") {
    let base = originalTextMap.get(node);
    if (base !== undefined) {
      const expectedEn = resolveEnglish(base).text;
      if (current !== base && current !== expectedEn) {
        base = current;
        originalTextMap.set(node, current);
      }
    } else {
      base = current;
    }
    const { text: target, needsRemote } = resolveEnglish(base);
    if (target !== base || needsRemote) {
      if (!originalTextMap.has(node)) {
        originalTextMap.set(node, base);
      }
      if (node.nodeValue !== target) {
        node.nodeValue = target;
      }
      if (needsRemote) {
        enqueueRemote(base);
      }
    }
  } else {
    const orig = originalTextMap.get(node);
    if (orig !== undefined) {
      if (orig !== current && !VI_DIACRITIC_RE.test(current)) {
        node.nodeValue = orig;
      }
      originalTextMap.delete(node);
    }
  }
}

function syncElementAttrs(el: Element, locale: Locale) {
  if (shouldSkipElement(el)) return;
  let stored = originalAttrMap.get(el);

  for (const attr of SYNC_ATTRS) {
    const val = el.getAttribute(attr);
    if (val === null || !val.trim()) continue;

    if (locale === "en") {
      let base = stored && attr in stored ? stored[attr] : undefined;
      if (base !== undefined) {
        const expectedEn = resolveEnglish(base).text;
        if (val !== base && val !== expectedEn) {
          base = val;
          stored![attr] = val;
        }
      } else {
        base = val;
      }
      const { text: target, needsRemote } = resolveEnglish(base);
      if (target !== base || needsRemote) {
        if (!stored) {
          stored = {};
          originalAttrMap.set(el, stored);
        }
        if (!(attr in stored)) {
          stored[attr] = base;
        }
        if (val !== target) {
          el.setAttribute(attr, target);
        }
        if (needsRemote) {
          enqueueRemote(base);
        }
      }
    } else if (stored && attr in stored) {
      if (stored[attr] !== val && !VI_DIACRITIC_RE.test(val)) {
        el.setAttribute(attr, stored[attr]);
      }
      delete stored[attr];
    }
  }
}

function syncSubtree(root: Node, locale: Locale) {
  if (root.nodeType === Node.TEXT_NODE) {
    syncTextNode(root as Text, locale);
    return;
  }
  if (root.nodeType !== Node.ELEMENT_NODE) return;

  const el = root as Element;
  if (shouldSkipElement(el)) return;

  syncElementAttrs(el, locale);

  const walker = document.createTreeWalker(
    el,
    NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT
  );
  let curr: Node | null = walker.nextNode();
  while (curr) {
    if (curr.nodeType === Node.TEXT_NODE) {
      syncTextNode(curr as Text, locale);
    } else if (curr.nodeType === Node.ELEMENT_NODE) {
      syncElementAttrs(curr as Element, locale);
    }
    curr = walker.nextNode();
  }
}

function PosLocaleDomSync({ locale }: { locale: Locale }) {
  useEffect(() => {
    activeLocaleRef = locale;
    document.documentElement.lang = locale;
    const root = document.getElementById("root") || document.body;
    if (!root) return;

    syncSubtree(root, locale);

    if (locale !== "en") {
      queuedSet.clear();
      return;
    }

    let rafId: number | null = null;
    const pendingNodes = new Set<Node>();

    const flush = () => {
      rafId = null;
      pendingNodes.forEach((n) => syncSubtree(n, "en"));
      pendingNodes.clear();
    };

    const observer = new MutationObserver((mutations) => {
      for (const m of mutations) {
        if (m.type === "characterData" && m.target) {
          pendingNodes.add(m.target);
        } else if (m.type === "attributes" && m.target) {
          pendingNodes.add(m.target);
        } else if (m.type === "childList") {
          m.addedNodes.forEach((n) => pendingNodes.add(n));
        }
      }
      if (pendingNodes.size > 0 && rafId === null) {
        rafId = window.requestAnimationFrame(flush);
      }
    });

    observer.observe(root, {
      subtree: true,
      childList: true,
      characterData: true,
      attributes: true,
      attributeFilter: [...SYNC_ATTRS],
    });

    return () => {
      observer.disconnect();
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, [locale]);

  return null;
}

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(() => {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved === "en" ? "en" : "vi";
  });

  const setLocale = (loc: Locale) => {
    localStorage.setItem(STORAGE_KEY, loc);
    setLocaleState(loc);
  };

  const t = (viText: string) =>
    locale === "en" ? resolveEnglish(viText).text : viText;

  return (
    <I18nContext.Provider value={{ locale, setLocale, t }}>
      <PosLocaleDomSync locale={locale} />
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used within I18nProvider");
  return ctx;
}
