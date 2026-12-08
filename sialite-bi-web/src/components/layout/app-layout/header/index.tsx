import NotificationDropdown from "@/components/shared/header/notification-dropdown";
import ThemeToggleButton from "@/components/shared/header/theme-toggler";
import UserDropdown from "@/components/shared/header/user-dropdown";
import { BrandMark } from "@/components/shared/sia-ui";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
} from "@/components/ui/input-group";
import { useSidebar } from "@/components/ui/sidebar";
import { useSmartBI } from "@/contexts";
import { useSiaTranslator } from "@/i18n/sia-dict";
import {
  HorizontalDotsIcon,
  MenuTwoIcon,
  SearchIcon,
  XIcon,
} from "@/icons";
import { cn } from "@/utils";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";

export default function AppHeader() {
  const inputRef = useRef<HTMLInputElement>(null);
  const { setQuickQuestion, setChatDrawerOpen } = useSmartBI();
  const { tr } = useSiaTranslator();
  const [searchValue, setSearchValue] = useState("");
  const [isApplicationMenuOpen, setApplicationMenuOpen] = useState(false);
  const { openMobile, toggleSidebar } = useSidebar();

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key === "k") {
        event.preventDefault();
        inputRef.current?.focus();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, []);

  const handleQuickAsk = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = searchValue.trim();
    if (!trimmed) {
      setChatDrawerOpen(true);
      return;
    }
    setQuickQuestion(trimmed);
    setSearchValue("");
    setChatDrawerOpen(true);
  };

  return (
    <header className="sticky top-0 z-40 flex w-full shrink-0 border-b border-slate-200/90 bg-[#F8FAFC]/95 backdrop-blur-xs dark:border-slate-800/90 dark:bg-[#0F172A]/95">
      <div className="mx-auto flex w-full max-w-[1600px] flex-col items-center justify-between xl:flex-row xl:px-7">
        <div className="flex w-full items-center justify-between gap-2 px-4 py-2.5 sm:gap-3 sm:px-6 xl:w-auto xl:justify-normal xl:px-0 xl:py-3">
          <Button
            variant="outline"
            size="icon"
            className="size-9 shrink-0 text-slate-500 dark:text-slate-400"
            onClick={toggleSidebar}
            aria-label={tr("Đóng mở thanh điều hướng")}
          >
            {openMobile ? (
              <XIcon className="size-5" />
            ) : (
              <MenuTwoIcon className="size-auto!" />
            )}
          </Button>

          <Link to="/" className="flex items-center gap-2 xl:hidden">
            <span className="flex size-8 items-center justify-center rounded-lg bg-slate-900 text-white dark:bg-white dark:text-slate-900">
              <BrandMark className="size-4" />
            </span>
            <span className="text-base font-bold text-slate-900 dark:text-white">
              SIA-Lite
            </span>
          </Link>

          <Button
            variant="ghost"
            size="icon"
            onClick={() => setApplicationMenuOpen((v) => !v)}
            aria-label={tr("Mở thanh công cụ")}
            className="size-9 text-slate-700 xl:hidden dark:text-slate-400"
          >
            <HorizontalDotsIcon />
          </Button>

          <div className="hidden xl:block">
            <form onSubmit={handleQuickAsk}>
              <Field className="w-80 2xl:w-96">
                <InputGroup className="h-9 border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900/80">
                  <InputGroupAddon align="inline-start">
                    <SearchIcon className="size-4 text-slate-400" />
                  </InputGroupAddon>
                  <InputGroupInput
                    ref={inputRef}
                    type="text"
                    value={searchValue}
                    onChange={(e) => setSearchValue(e.target.value)}
                    placeholder={tr("Tra cứu nhanh số liệu (Ctrl+K)…")}
                    className="text-xs text-slate-800 placeholder:text-slate-400 dark:text-white/90 dark:placeholder:text-slate-500"
                  />
                </InputGroup>
              </Field>
            </form>
          </div>
        </div>

        <div
          className={cn(
            "w-full items-center justify-between gap-3 border-t border-slate-200/80 px-4 py-2.5 sm:px-6 xl:flex xl:w-auto xl:justify-end xl:border-t-0 xl:px-0 xl:py-3 dark:border-slate-800",
            isApplicationMenuOpen ? "flex" : "hidden",
          )}
        >
          <div className="flex items-center gap-2">
            <ThemeToggleButton />
            <NotificationDropdown />
          </div>

          <UserDropdown />
        </div>
      </div>
    </header>
  );
}
