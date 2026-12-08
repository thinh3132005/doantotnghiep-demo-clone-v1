import type React from "react";

export type SubItem = {
  key: string;
  label: string;
  path: string;
  pro?: boolean;
  new?: boolean;
  adminOnly?: boolean;
  hideForStoreManager?: boolean;
  target?: string;
};

export type NavItem = {
  key: string;
  label: string;
  icon: React.ReactNode;
  path?: string;
  new?: boolean;
  adminOnly?: boolean;
  hideForStoreManager?: boolean;
  target?: string;
  subItems?: SubItem[];
};

export type MenuType = "main" | "support" | "others";
