import { useSmartBI } from "@/contexts";
import { prefetchRouteData } from "@/services/smartbi-api";
import { cn } from "@/utils";
import { Link } from "react-router";
import type { SubItem } from "./types";

interface SidebarSubmenuItemProps {
  subItem: SubItem;
  isActive: boolean;
}

export default function SidebarSubmenuItem({
  subItem,
  isActive,
}: SidebarSubmenuItemProps) {
  const { filters } = useSmartBI();
  return (
    <li>
      <Link
        to={subItem.path}
        target={subItem.target}
        onMouseEnter={() => prefetchRouteData(subItem.path, filters.location)}
        onFocus={() => prefetchRouteData(subItem.path, filters.location)}
        className={cn(
          "group menu-dropdown-item",
          isActive
            ? "menu-dropdown-item-active"
            : "menu-dropdown-item-inactive",
        )}
      >
        {subItem.label}
      </Link>
    </li>
  );
}
