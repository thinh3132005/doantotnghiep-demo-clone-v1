import { Suspense, useEffect, type ReactNode } from "react";
import { I18nextProvider } from "react-i18next";

import i18n from "./config";
import { useLocale } from "./hooks";
import { translateSiaText } from "./sia-dict";

const ORIGINAL_TEXT = new WeakMap<Text, string>();
const ORIGINAL_ATTRS = new WeakMap<Element, Record<string, string>>();
const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "CODE", "PRE", "TEXTAREA", "NOSCRIPT"]);
const TRANSLATED_ATTRS = ["placeholder", "title", "aria-label"] as const;

const VI_DIACRITIC_RE =
  /[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]/i;
const SKIP_VALUE_RE = /^[\d\s.,:%/+\-–—()[\]•·$₫]+$|^https?:\/\/|^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const CACHE_KEY = "sia_gtrans_vi_en_v1";
const remoteCache = new Map<string, string>();
const inflightSet = new Set<string>();
const queuedSet = new Set<string>();
let batchTimer: number | null = null;
let activeLocaleRef: "vi" | "en" = "vi";

// Hydrate persistent cache once
try {
  const raw = localStorage.getItem(CACHE_KEY);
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
    localStorage.setItem(CACHE_KEY, JSON.stringify(Object.fromEntries(trimmed)));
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

  // Layer 1A: Curated retail/BI dictionary
  const dictVal = translateSiaText(orig, "en");
  if (dictVal !== orig && !VI_DIACRITIC_RE.test(dictVal)) {
    return { text: dictVal, needsRemote: false };
  }

  // Layer 1B: Persistent Google-Translate cache
  const cached = remoteCache.get(trimmed);
  if (cached) {
    return { text: orig.replace(trimmed, cached), needsRemote: false };
  }

  // Check if still contains Vietnamese diacritics -> queue for Layer 2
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
      const resp = await fetch("/api/sia/translate/", {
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
            syncSubtree(document.body, "en");
          }
        }
      }
    } catch {
      // Network fallback: keep Layer 1 dictionary result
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

function isInsideSkippedElement(node: Node): boolean {
  let el: Element | null =
    node.nodeType === Node.ELEMENT_NODE
      ? (node as Element)
      : node.parentElement;
  while (el) {
    if (SKIP_TAGS.has(el.tagName)) return true;
    if (el.getAttribute("data-no-i18n") === "true") return true;
    el = el.parentElement;
  }
  return false;
}

function syncTextNode(node: Text, locale: "vi" | "en") {
  if (isInsideSkippedElement(node)) return;
  const current = node.nodeValue ?? "";
  if (!current.trim()) return;

  if (locale === "en") {
    const existingOrig = ORIGINAL_TEXT.get(node);
    const sourceText = existingOrig ?? current;
    const { text: translated, needsRemote } = resolveEnglish(sourceText);

    // Only track nodes we actually translate (never record already-English React nodes like "Store Owner")
    if (translated !== sourceText || needsRemote) {
      if (!existingOrig) {
        ORIGINAL_TEXT.set(node, current);
      }
      if (translated !== current) {
        node.nodeValue = translated;
      }
      if (needsRemote) {
        enqueueRemote(sourceText);
      }
    }
  } else {
    const orig = ORIGINAL_TEXT.get(node);
    if (orig !== undefined) {
      // Only restore if React hasn't already re-rendered fresh Vietnamese text
      if (orig !== current && !VI_DIACRITIC_RE.test(current)) {
        node.nodeValue = orig;
      }
      ORIGINAL_TEXT.delete(node);
    }
  }
}

function syncElementAttrs(el: Element, locale: "vi" | "en") {
  if (isInsideSkippedElement(el)) return;
  let saved = ORIGINAL_ATTRS.get(el);
  for (const attr of TRANSLATED_ATTRS) {
    const val = el.getAttribute(attr);
    if (!val) continue;
    if (locale === "en") {
      const sourceText = saved && attr in saved ? saved[attr] : val;
      const { text: translated, needsRemote } = resolveEnglish(sourceText);
      if (translated !== sourceText || needsRemote) {
        if (!saved) {
          saved = {};
          ORIGINAL_ATTRS.set(el, saved);
        }
        if (!(attr in saved)) {
          saved[attr] = val;
        }
        if (translated !== val) {
          el.setAttribute(attr, translated);
        }
        if (needsRemote) {
          enqueueRemote(sourceText);
        }
      }
    } else if (saved && attr in saved) {
      if (saved[attr] !== val && !VI_DIACRITIC_RE.test(val)) {
        el.setAttribute(attr, saved[attr]);
      }
      delete saved[attr];
    }
  }
}

function syncSubtree(root: Node, locale: "vi" | "en") {
  if (root.nodeType === Node.TEXT_NODE) {
    syncTextNode(root as Text, locale);
    return;
  }
  if (root.nodeType !== Node.ELEMENT_NODE) return;

  syncElementAttrs(root as Element, locale);
  const walker = document.createTreeWalker(
    root,
    NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
  );
  let cur: Node | null = walker.nextNode();
  while (cur) {
    if (cur.nodeType === Node.TEXT_NODE) {
      syncTextNode(cur as Text, locale);
    } else if (cur.nodeType === Node.ELEMENT_NODE) {
      syncElementAttrs(cur as Element, locale);
    }
    cur = walker.nextNode();
  }
}

function SiaLocaleDomSync() {
  const locale = useLocale();

  useEffect(() => {
    const targetLocale: "vi" | "en" = locale === "en" ? "en" : "vi";
    activeLocaleRef = targetLocale;
    document.documentElement.lang = targetLocale;
    syncSubtree(document.body, targetLocale);

    if (targetLocale !== "en") {
      queuedSet.clear();
      return;
    }

    let rafId = 0;
    const pendingNodes = new Set<Node>();
    const flush = () => {
      rafId = 0;
      pendingNodes.forEach((n) => syncSubtree(n, "en"));
      pendingNodes.clear();
    };

    const observer = new MutationObserver((mutations) => {
      for (const m of mutations) {
        if (m.type === "characterData" && m.target.nodeType === Node.TEXT_NODE) {
          const tNode = m.target as Text;
          const val = tNode.nodeValue ?? "";
          if (val.trim()) {
            const existingOrig = ORIGINAL_TEXT.get(tNode);
            const expectedEn =
              existingOrig !== undefined
                ? resolveEnglish(existingOrig).text
                : null;
            if (val !== expectedEn) {
              ORIGINAL_TEXT.delete(tNode);
              pendingNodes.add(tNode);
            }
          }
        } else if (m.type === "childList") {
          m.addedNodes.forEach((n) => pendingNodes.add(n));
        } else if (m.type === "attributes" && m.target.nodeType === Node.ELEMENT_NODE) {
          const el = m.target as Element;
          const attr = m.attributeName;
          if (attr && (TRANSLATED_ATTRS as readonly string[]).includes(attr)) {
            const saved = ORIGINAL_ATTRS.get(el);
            const currentVal = el.getAttribute(attr) ?? "";
            const expectedEn =
              saved && attr in saved ? resolveEnglish(saved[attr]).text : null;
            if (currentVal && currentVal !== expectedEn) {
              if (saved && attr in saved) delete saved[attr];
              pendingNodes.add(el);
            }
          }
        }
      }
      if (pendingNodes.size > 0 && !rafId) {
        rafId = window.requestAnimationFrame(flush);
      }
    });

    observer.observe(document.body, {
      subtree: true,
      childList: true,
      characterData: true,
      attributes: true,
      attributeFilter: ["placeholder", "title", "aria-label"],
    });

    return () => {
      observer.disconnect();
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [locale]);

  return null;
}

interface I18nProviderProps {
  children: ReactNode;
  fallback?: ReactNode;
}

export default function I18nProvider({
  children,
  fallback = null,
}: I18nProviderProps) {
  return (
    <I18nextProvider i18n={i18n}>
      <SiaLocaleDomSync />
      <Suspense fallback={fallback}>{children}</Suspense>
    </I18nextProvider>
  );
}
