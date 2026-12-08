import { Sidebar, SidebarContent, useSidebar } from "@/components/ui/sidebar";
import { useSmartBI } from "@/contexts";
import { useMemo, useState } from "react";
import { useLocation } from "react-router";
import { navItems, othersItems, supportItems } from "./data";
import AppSidebarHeader from "./sidebar-header";
import SidebarNavGroup from "./sidebar-nav-group";
import type { MenuType, NavItem } from "./types";

const filterByRole = (
  items: NavItem[],
  isAdmin: boolean,
  isStoreManager: boolean,
): NavItem[] =>
  items
    .filter(
      (item) =>
        (!item.adminOnly || isAdmin) &&
        (!item.hideForStoreManager || !isStoreManager),
    )
    .map((item) =>
      item.subItems
        ? {
            ...item,
            subItems: item.subItems.filter(
              (s) =>
                (!s.adminOnly || isAdmin) &&
                (!s.hideForStoreManager || !isStoreManager),
            ),
          }
        : item,
    );

export default function AppSidebar() {
  const { open, isMobile, isHovered } = useSidebar();
  const { isAdmin, session } = useSmartBI();
  const { pathname } = useLocation();
  const isStoreManager = session?.sia_role === "STORE_MANAGER";

  const showContent = open || isHovered || isMobile;

  const sections = useMemo(
    () =>
      [
        {
          type: "main" as MenuType,
          label: "Phân tích & Kế hoạch",
          items: filterByRole(navItems, isAdmin, isStoreManager),
        },
        {
          type: "support" as MenuType,
          label: "Giám sát & Báo cáo",
          items: filterByRole(supportItems, isAdmin, isStoreManager),
        },
        {
          type: "others" as MenuType,
          label: "Quản trị",
          items: filterByRole(othersItems, isAdmin, isStoreManager),
        },
      ].filter((s) => s.items.length > 0),
    [isAdmin, isStoreManager],
  );

  const findMatchingSubmenu = (path: string) => {
    for (const section of sections) {
      for (let index = 0; index < section.items.length; index++) {
        const nav = section.items[index];
        if (nav.subItems?.some((subItem) => subItem.path === path)) {
          return { type: section.type, index };
        }
      }
    }
    return null;
  };

  const [openSubmenu, setOpenSubmenu] = useState<{
    type: MenuType;
    index: number;
  } | null>(() => findMatchingSubmenu(pathname));

  const [prevPathname, setPrevPathname] = useState(pathname);
  if (prevPathname !== pathname) {
    setPrevPathname(pathname);
    setOpenSubmenu(findMatchingSubmenu(pathname));
  }

  const handleSubmenuToggle = (index: number, menuType: MenuType) => {
    setOpenSubmenu((prev) =>
      prev && prev.type === menuType && prev.index === index
        ? null
        : { type: menuType, index },
    );
  };

  return (
    <Sidebar side="left" collapsible="icon">
      <AppSidebarHeader showContent={showContent} />

      <SidebarContent className="overflow-y-auto px-5 duration-300 ease-linear">
        <nav className="mb-6">
          <div className="flex flex-col gap-5">
            {sections.map((section) => (
              <SidebarNavGroup
                key={section.type}
                labelKey={section.label}
                menuType={section.type}
                items={section.items}
                openSubmenu={openSubmenu}
                showContent={showContent}
                pathname={pathname}
                onToggleSubmenu={handleSubmenuToggle}
              />
            ))}
          </div>
        </nav>
      </SidebarContent>
    </Sidebar>
  );
}
