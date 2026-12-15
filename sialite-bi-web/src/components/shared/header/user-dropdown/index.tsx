import { Badge } from "@/components/ui/badge";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown";
import { useSmartBI } from "@/contexts";
import {
  getLanguage,
  languages,
  useChangeLocale,
  useLocale,
  type Locale,
} from "@/i18n";
import { useSiaTranslator } from "@/i18n/sia-dict";
import {
  AlertIcon,
  ChevronDownIcon,
  GearIcon,
  GlobeIcon,
  LogOutIcon,
  UserCircleIcon,
} from "@/icons";
import { cn } from "@/utils";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

export default function UserDropdown() {
  const { session, isAdmin, signOut } = useSmartBI();
  const locale = useLocale();
  const changeLocale = useChangeLocale();
  const { tr } = useSiaTranslator();
  const navigate = useNavigate();
  const [isOpen, setIsOpen] = useState(false);

  const currentLanguage = getLanguage(locale);
  const CurrentFlagIcon = currentLanguage.FlagIcon;
  const username = session?.username || tr("Người dùng");
  const displayName = session?.full_name || username;
  const initial = displayName.slice(0, 1).toUpperCase();
  const rawRoleLabel =
    session?.sia_role_label || (isAdmin ? "Quản trị" : "Quản lý");
  const roleLabel = tr(rawRoleLabel);

  const handleSignOut = async () => {
    setIsOpen(false);
    await signOut();
    void navigate("/signin", { replace: true });
  };

  return (
    <DropdownMenu open={isOpen} onOpenChange={setIsOpen}>
      <DropdownMenuTrigger className="dropdown-toggle flex items-center gap-2.5 text-gray-700 dark:text-gray-300">
        <span className="flex size-10 items-center justify-center rounded-xl bg-brand-500/15 text-sm font-bold text-brand-600 dark:bg-brand-500/25 dark:text-brand-300">
          {initial}
        </span>

        <div className="hidden text-start sm:block">
          <span
            className="block max-w-44 truncate text-sm font-semibold text-gray-800 dark:text-white"
            data-no-i18n="true"
          >
            {displayName}
          </span>
          <span className="block text-[11px] text-gray-500 dark:text-gray-400">
            {roleLabel}
          </span>
        </div>

        <ChevronDownIcon
          className={cn(
            "size-4 text-slate-900 duration-200 dark:text-slate-100",
            isOpen ? "rotate-180" : "rotate-0",
          )}
        />
      </DropdownMenuTrigger>

      <DropdownMenuContent align="end" sideOffset={12} className="w-72 p-3">
        <div className="px-3 py-2">
          <div className="flex items-center justify-between gap-2">
            <span
              className="truncate text-sm font-semibold text-gray-800 dark:text-white"
              data-no-i18n="true"
            >
              {displayName}
            </span>
            <Badge color={isAdmin ? "success" : "info"} size="sm">
              {roleLabel}
            </Badge>
          </div>
          {session?.email && (
            <span className="mt-1 block truncate text-xs text-gray-500 dark:text-gray-400">
              {session.email}
            </span>
          )}
        </div>

        <DropdownMenuSeparator />

        <DropdownMenuItem
          render={<Link to="/account" />}
          onClick={() => setIsOpen(false)}
        >
          <UserCircleIcon className="size-5" />
          {tr("Thông tin tài khoản")}
        </DropdownMenuItem>

        <DropdownMenuItem
          render={<Link to="/alerts" />}
          onClick={() => setIsOpen(false)}
        >
          <AlertIcon className="size-5" />
          {tr("Cảnh báo vận hành")}
        </DropdownMenuItem>

        {isAdmin && (
          <DropdownMenuItem
            render={<Link to="/admin/settings" />}
            onClick={() => setIsOpen(false)}
          >
            <GearIcon className="size-5" />
            {tr("Quản trị Người dùng & Tham số")}
          </DropdownMenuItem>
        )}

        {locale !== "vi" && (
          <DropdownMenuSub>
            <DropdownMenuSubTrigger showIcon>
              <GlobeIcon className="size-5" />
              <span>{tr("Ngôn ngữ")}</span>
              <span className="ms-auto me-1 inline-flex items-center gap-1.5 rounded-full border border-slate-200/90 bg-slate-50 py-0.5 ps-1 pe-2 text-[11px] font-semibold text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
                <CurrentFlagIcon className="size-4 shrink-0 rounded-full object-cover" />
                <span>{currentLanguage.shortName}</span>
              </span>
            </DropdownMenuSubTrigger>
            <DropdownMenuSubContent
              side="inline-start"
              align="start"
              sideOffset={6}
              className="min-w-48 p-2"
            >
              <DropdownMenuRadioGroup
                value={locale}
                onValueChange={(next) => {
                  void changeLocale(next as Locale);
                }}
              >
                {languages
                  .filter((l) => l.id === "vi")
                  .map(({ id, name, FlagIcon }) => (
                    <DropdownMenuRadioItem key={id} value={id}>
                      <FlagIcon className="size-5 shrink-0 rounded-full object-cover" />
                      <span data-no-i18n="true">{name}</span>
                    </DropdownMenuRadioItem>
                  ))}
              </DropdownMenuRadioGroup>
            </DropdownMenuSubContent>
          </DropdownMenuSub>
        )}

        <DropdownMenuSeparator />

        <DropdownMenuItem
          variant="destructive"
          onClick={() => void handleSignOut()}
        >
          <LogOutIcon />
          {tr("Đăng xuất")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
