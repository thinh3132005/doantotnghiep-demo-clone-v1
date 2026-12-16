const TOKEN_KEY = "retailpro_token";
const LEGACY_SERVER_KEY = "retailpro_server_url";

// Permanent 24/7 VPS HTTPS backend endpoint (zero cold-start on 4G/5G & any Wi-Fi)
export const PUBLIC_API_BASE_URL =
  (import.meta.env.VITE_DEFAULT_SERVER_URL as string | undefined)?.trim() ||
  "https://pos.217-216-37-150.sslip.io";

// Clear any legacy manually-saved LAN IP so older APK installs immediately switch to permanent cloud HTTPS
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

// Silently warm up Render Free instance as soon as the Android APK opens
if (isNativeApp()) {
  fetch(resolveApiUrl("/api/health", PUBLIC_API_BASE_URL)).catch(() => {
    // ignore background warm-up errors
  });
}

async function fetchWithAutoFallback(path: string, init: RequestInit): Promise<Response> {
  if (!isNativeApp()) {
    return fetch(path, init);
  }
  const url = resolveApiUrl(path, PUBLIC_API_BASE_URL);
  let lastRes: Response | null = null;
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const res = await fetch(url, init);
      if (res.status !== 502 && res.status !== 503 && res.status !== 504) {
        return res;
      }
      lastRes = res;
    } catch (err) {
      if (attempt === 2) throw err;
    }
    await new Promise((r) => setTimeout(r, 3000));
  }
  return lastRes as Response;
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

  if (res.status === 403 && token && token === getToken() && path !== "/api/auth/me") {
    window.dispatchEvent(new Event("retailpro:refresh-access"));
  }
  if (res.status === 401 && token === getToken()) {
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
    throw Object.assign(new Error(message), {status:res.status});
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
