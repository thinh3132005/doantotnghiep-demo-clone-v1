import {
  AlertIcon,
  BarChartIcon,
  BoxIcon,
  CartIcon,
  ChatIcon,
  DatabaseIcon,
  FilePdfIcon,
  GearIcon,
  LayoutGridIcon,
  PieChartIcon,
  UserCircleIcon,
} from "@/icons";
import type { NavItem } from "./types";

export const navItems: NavItem[] = [
  {
    icon: <LayoutGridIcon className="size-4.5" />,
    key: "home",
    label: "Tổng quan",
    path: "/",
  },
  {
    icon: <BarChartIcon className="size-4.5" />,
    key: "salesDashboard",
    label: "Bán hàng",
    path: "/sales",
  },
  {
    icon: <BoxIcon className="size-4.5" />,
    key: "inventoryDashboard",
    label: "Tồn kho",
    path: "/inventory",
  },
  {
    icon: <BarChartIcon className="size-4.5" />,
    key: "forecast",
    label: "Dự báo 8 tuần",
    path: "/forecast",
    hideForStoreManager: true,
  },
  {
    icon: <CartIcon className="size-4.5" />,
    key: "replenishment",
    label: "Đề xuất đặt hàng",
    path: "/replenishment",
    hideForStoreManager: true,
  },
  {
    icon: <PieChartIcon className="size-4.5" />,
    key: "abcXyz",
    label: "Phân nhóm hàng hóa",
    path: "/abc-xyz",
    hideForStoreManager: true,
  },
];

export const supportItems: NavItem[] = [
  {
    icon: <AlertIcon className="size-4.5" />,
    key: "alertsCenter",
    label: "Cảnh báo vận hành",
    path: "/alerts",
  },
  {
    icon: <ChatIcon className="size-4.5" />,
    key: "aiAssistant",
    label: "Tra cứu số liệu",
    path: "/assistant",
  },
  {
    icon: <FilePdfIcon className="size-4.5" />,
    key: "reportsExport",
    label: "Báo cáo tổng hợp",
    path: "/reports",
  },
  {
    icon: <UserCircleIcon className="size-4.5" />,
    key: "myAccount",
    label: "Tài khoản cá nhân",
    path: "/account",
  },
];

export const othersItems: NavItem[] = [
  {
    icon: <GearIcon className="size-4.5" />,
    key: "adminSettings",
    label: "Người dùng & Tham số",
    path: "/admin/settings",
    adminOnly: true,
  },
  {
    icon: <DatabaseIcon className="size-4.5" />,
    key: "dataManagement",
    label: "Dữ liệu & Tích hợp",
    path: "/admin/data",
    adminOnly: true,
  },
];
