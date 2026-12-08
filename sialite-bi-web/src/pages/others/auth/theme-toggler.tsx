import { useTheme } from "@/contexts";
import { MoonIcon, SunIcon } from "@/icons";

export default function ThemeToggler() {
  const { theme, toggleTheme } = useTheme();
  const isDark = theme === "dark";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={isDark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
      title={isDark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
      className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 focus-visible:border-brand-500 focus-visible:ring-3 focus-visible:ring-brand-500/20 focus-visible:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:border-slate-600 dark:hover:bg-slate-800"
    >
      <MoonIcon className="block size-4 text-slate-600 dark:hidden" />
      <SunIcon className="hidden size-4 text-amber-300 dark:block" />
      <span className="hidden sm:inline">{isDark ? "Giao diện sáng" : "Giao diện tối"}</span>
    </button>
  );
}
