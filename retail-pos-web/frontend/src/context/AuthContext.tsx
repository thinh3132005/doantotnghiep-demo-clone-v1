import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, getToken, setToken } from "../api/client";
import type { User } from "../types";

interface StoreInfo {
  store_name: string;
  store_address: string;
  store_phone: string;
}

interface AuthContextValue {
  user: User | null;
  storeInfo: StoreInfo;
  loading: boolean;
  login: (username: string, password: string, loginRole?: "owner" | "staff") => Promise<void>;
  setSession: (token: string, user: User) => void;
  logout: () => void;
}

const defaultStore: StoreInfo = {
  store_name: "RetailPro Mart - Chi nhánh Trung tâm",
  store_address: "128 Nguyễn Trãi, Thanh Xuân, Hà Nội",
  store_phone: "024 3888 9999",
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [storeInfo, setStoreInfo] = useState<StoreInfo>(defaultStore);
  const [loading, setLoading] = useState(true);

  const loadSession = useCallback(async () => {
    try {
      const info = await apiRequest<StoreInfo>("/api/auth/store-info").catch(() => defaultStore);
      setStoreInfo(info);
      if (getToken()) {
        const me = await apiRequest<User>("/api/auth/me");
        setUser(me);
      }
    } catch {
      setToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSession();
    const onUnauth = () => setUser(null);
    const onServerChanged = () => {
      void loadSession();
    };
    window.addEventListener("retailpro:unauthorized", onUnauth);
    window.addEventListener("retailpro:server-changed", onServerChanged);
    return () => {
      window.removeEventListener("retailpro:unauthorized", onUnauth);
      window.removeEventListener("retailpro:server-changed", onServerChanged);
    };
  }, [loadSession]);

  useEffect(() => {
    if (!user?.parent_owner_id) return;
    const token = getToken();
    let disposed = false;
    let checking = false;
    const refresh = async () => {
      if (checking || !token || token !== getToken() || document.hidden) return;
      checking = true;
      try {
        const me = await apiRequest<User>("/api/auth/me");
        if (!disposed && token === getToken() && me.id === user.id &&
            JSON.stringify(me.permissions) !== JSON.stringify(user.permissions)) setUser(me);
      } catch {
        // A locked account triggers the shared 401 handler. Retry transient failures.
      } finally {
        checking = false;
      }
    };
    const timer = window.setInterval(refresh, 10000);
    window.addEventListener("focus", refresh);
    window.addEventListener("retailpro:refresh-access", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      disposed = true;
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
      window.removeEventListener("retailpro:refresh-access", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [user]);

  const login = async (username: string, password: string, loginRole?: "owner" | "staff") => {
    const res = await apiRequest<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password, login_role: loginRole }),
    });
    setToken(res.access_token);
    setUser(res.user);
  };

  const setSession = (token: string, nextUser: User) => {
    setToken(token);
    setUser(nextUser);
  };

  const logout = () => {
    setToken(null);
    setUser(null);
  };

  const effectiveStoreInfo: StoreInfo = {
    store_name: user?.store_name?.trim() || storeInfo.store_name,
    store_address: user?.address?.trim() || storeInfo.store_address,
    store_phone: user?.phone?.trim() || storeInfo.store_phone,
  };

  useEffect(() => {
    document.title = user
      ? `${effectiveStoreInfo.store_name} — Quản lý bán hàng & kho`
      : "Hệ thống Quản lý Bán hàng & Kho";
  }, [user, effectiveStoreInfo.store_name]);

  return (
    <AuthContext.Provider value={{ user, storeInfo: effectiveStoreInfo, loading, login, setSession, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
