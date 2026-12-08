const TOKEN_KEY = "retailpro_token";
const LEGACY_SERVER_KEY = "retailpro_server_url";

// Public HTTPS backend endpoint (configure via VITE_DEFAULT_SERVER_URL in .env)
export const PUBLIC_API_BASE_URL =
  (import.meta.env.VITE_DEFAULT_SERVER_URL as string | undefined)?.trim() ||
  "http://localhost:8010";

// Optional local LAN fallback if public tunnel is temporarily offline on same Wi-Fi
const LAN_FALLBACK_URL =
  (import.meta.env.VITE_LAN_FALLBACK_URL as string | undefined)?.trim() ||
  "http://localhost:8010";

// Clear any legacy manually-saved LAN IP so older APK installs immediately switch to automatic HTTPS
try {
  localStorage.removeItem(LEGACY_SERVER_KEY);
} catch {
  // ignore storage errors
}

export function isNativeApp(): boolean {
  const cap = (window as unknown as { Capacitor?: { isNativePlatform?: () => boolean } }).Capacitor;
  if (cap?.isNativePlatform?.()) return true;
  const proto = window.location.protocol;
  return proto === "capacitor:" || proto === "ionic:";
}

export function resolveApiUrl(path: string, baseOverride?: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  if (!isNativeApp()) return path;
  const base = (baseOverride || PUBLIC_API_BASE_URL).replace(/\/+$/, "");
  return `${base}${path.startsWith("/") ? path : `/${path}`}`;
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function fetchWithAutoFallback(path: string, init: RequestInit): Promise<Response> {
  if (!isNativeApp()) {
    return fetch(path, init);
  }
  try {
    const res = await fetch(resolveApiUrl(path, PUBLIC_API_BASE_URL), init);
    // If Cloudflare tunnel returned 502/503/530, try local LAN seamlessly
    if (res.status === 502 || res.status === 503 || res.status === 530) {
      try {
        return await fetch(resolveApiUrl(path, LAN_FALLBACK_URL), init);
      } catch {
        return res;
      }
    }
    return res;
  } catch {
    // Public endpoint unreachable -> try local LAN transparently
    return fetch(resolveApiUrl(path, LAN_FALLBACK_URL), init);
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetchWithAutoFallback(path, { ...options, headers });
  } catch {
    throw new Error("Không thể kết nối tới máy chủ. Vui lòng kiểm tra kết nối mạng (4G/Wi-Fi).");
  }

  if (res.status === 401) {
    setToken(null);
    if (!path.includes("/api/auth/login")) {
      window.dispatchEvent(new Event("retailpro:unauthorized"));
    }
  }
  if (!res.ok) {
    let message = `Lỗi hệ thống (${res.status})`;
    try {
      const err = await res.json();
      if (typeof err.detail === "string") message = err.detail;
      else if (Array.isArray(err.detail) && err.detail[0]?.msg) message = err.detail[0].msg;
    } catch {
      // ignore json parse failure
    }
    throw new Error(message);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export async function apiDownload(path: string, filename: string): Promise<void> {
  const token = getToken();
  const res = await fetchWithAutoFallback(path, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) throw new Error("Không thể tải file báo cáo");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
