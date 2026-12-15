import { BrandMark } from "@/components/shared/sia-ui";
import { SidebarHeader } from "@/components/ui/sidebar";
import { useSiaTranslator } from "@/i18n/sia-dict";
import { cn } from "@/utils";
import { Link } from "react-router";

interface AppSidebarHeaderProps {
  showContent: boolean;
}

export default function AppSidebarHeader({
  showContent,
}: AppSidebarHeaderProps) {
  const { tr } = useSiaTranslator();
  return (
    <SidebarHeader className="px-5 pt-5 pb-5">
      <Link
        to="/"
        className={cn(
          "flex items-center gap-2.5",
          !showContent ? "justify-center" : "justify-start",
        )}
      >
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-slate-900 text-white dark:bg-white dark:text-slate-900">
          <BrandMark className="size-4" />
        </span>
        {showContent && (
          <div className="min-w-0">
            <span className="block truncate text-[15px] font-bold tracking-tight text-slate-900 dark:text-white">
              MartVi Insight
            </span>
            <span className="block truncate text-[11px] text-slate-500 dark:text-slate-400">
              {tr("Bán hàng & Tồn kho")}
            </span>
          </div>
        )}
      </Link>
    </SidebarHeader>
  );
}
