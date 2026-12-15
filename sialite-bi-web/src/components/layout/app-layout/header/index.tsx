import NotificationDropdown from "@/components/shared/header/notification-dropdown";
import ThemeToggleButton from "@/components/shared/header/theme-toggler";
import UserDropdown from "@/components/shared/header/user-dropdown";
import { BrandMark } from "@/components/shared/sia-ui";
import { Button } from "@/components/ui/button";
import { navItems, supportItems, othersItems } from "../sidebar/data";
import { useSidebar } from "@/components/ui/sidebar";
import { useSmartBI } from "@/contexts";
import { useSiaTranslator } from "@/i18n/sia-dict";
import { HorizontalDotsIcon, MenuTwoIcon, SearchIcon, XIcon } from "@/icons";
import { cn } from "@/utils";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useLocation } from "react-router";

export default function AppHeader() {
  const dialog = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [selected, setSelected] = useState(0);
  const {
    setQuickQuestion,
    setChatDrawerOpen,
    session,
    isAdmin,
    chatDrawerOpen,
  } = useSmartBI();
  const { tr } = useSiaTranslator();
  const [searchValue, setSearchValue] = useState("");
  const [isApplicationMenuOpen, setApplicationMenuOpen] = useState(false);
  const { openMobile, toggleSidebar, setOpenMobile, setOpen } = useSidebar();
  const norm = (s: string) =>
    s
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replaceAll("đ", "d")
      .trim();
  const matches = [...navItems, ...supportItems, ...othersItems].filter(
    (item) =>
      (!item.adminOnly || isAdmin) &&
      (!item.hideForStoreManager || session?.sia_role !== "STORE_MANAGER") &&
      norm(item.label + " " + item.path).includes(norm(searchValue)),
  );
  const choices = matches.length + (searchValue.trim() ? 1 : 0);
  const openSearch = () => {
    setSearchValue("");
    setSelected(0);
    dialog.current?.showModal();
  };
  const choose = (i: number) => {
    dialog.current?.close();
    if (matches[i]?.path) {
      setChatDrawerOpen(false);
      void navigate(matches[i].path!);
    } else if (searchValue.trim()) {
      setQuickQuestion(searchValue.trim());
      if (pathname !== "/assistant") setChatDrawerOpen(true);
    }
  };
  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        openSearch();
      }
      if (event.key === "Escape" && !dialog.current?.open) {
        if (
          !dialog.current?.open &&
          !chatDrawerOpen &&
          !openMobile &&
          !isApplicationMenuOpen &&
          (event.target === document.body ||
            (event.target as Element)?.closest?.("[data-sidebar]"))
        )
          setOpen(false);
        setOpenMobile(false);
        setChatDrawerOpen(false);
        setApplicationMenuOpen(false);
      }
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [
    setOpenMobile,
    setChatDrawerOpen,
    setOpen,
    chatDrawerOpen,
    openMobile,
    isApplicationMenuOpen,
  ]);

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
              MartVi Insight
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

          <button
            className="flex h-9 items-center gap-2 rounded-lg border border-slate-200 px-2 text-xs text-slate-500 xl:w-72 dark:border-slate-700 dark:text-slate-300"
            aria-label="Tìm trang hoặc hỏi dữ liệu"
            onClick={openSearch}
          >
            <SearchIcon className="size-4" />
            <span className="hidden xl:inline">
              Tìm trang hoặc hỏi dữ liệu (Ctrl+K)
            </span>
          </button>
          {pathname !== "/assistant" && (
            <button
              type="button"
              aria-label="Hỏi đáp dữ liệu"
              className="h-9 rounded-lg bg-teal-700 px-3 text-xs font-semibold text-white"
              onClick={() => setChatDrawerOpen(!chatDrawerOpen)}
            >
              AI
            </button>
          )}
          <dialog
            ref={dialog}
            aria-label="Điều hướng nhanh"
            className="m-auto w-[min(92vw,30rem)] rounded-xl border border-slate-200 bg-white p-3 text-slate-900 shadow-xl backdrop:bg-black/40 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
            onClick={(e) => {
              if (e.target === dialog.current) dialog.current.close();
            }}
          >
            <div className="flex items-center gap-2">
              <input
                autoFocus
                aria-label="Tìm trang"
                placeholder="Nhập tên trang hoặc câu hỏi…"
                className="h-11 min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-500 focus:border-indigo-500 focus:ring-indigo-500 dark:border-slate-600 dark:bg-slate-800 dark:text-white dark:caret-white dark:placeholder:text-slate-400 dark:focus:border-indigo-400 dark:focus:ring-indigo-400"
                value={searchValue}
                onChange={(e) => {
                  setSearchValue(e.target.value);
                  setSelected(0);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    choose(selected);
                  }
                  if (["ArrowUp", "ArrowDown"].includes(e.key) && choices) {
                    e.preventDefault();
                    const next =
                      (selected + (e.key === "ArrowUp" ? -1 : 1) + choices) %
                      choices;
                    setSelected(next);
                    document
                      .getElementById("nav-choice-" + next)
                      ?.scrollIntoView({ block: "nearest" });
                  }
                }}
              />
              <button
                onClick={() => dialog.current?.close()}
                aria-label="Đóng tìm kiếm"
              >
                <XIcon className="size-5" />
              </button>
            </div>
            <div
              key={searchValue}
              className="sia-search-results mt-2 custom-scrollbar"
            >
              {Array.from({ length: choices }, (_, i) => (
                <button
                  type="button"
                  id={"nav-choice-" + i}
                  key={i}
                  onClick={() => choose(i)}
                  className={cn(
                    "block w-full truncate rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-100 dark:hover:bg-slate-800",
                    i === selected &&
                      "bg-indigo-50 font-semibold text-indigo-700 dark:bg-indigo-950 dark:text-indigo-200",
                  )}
                >
                  {matches[i]?.label ?? "Hỏi trợ lý · " + searchValue}
                </button>
              ))}
            </div>
          </dialog>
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
