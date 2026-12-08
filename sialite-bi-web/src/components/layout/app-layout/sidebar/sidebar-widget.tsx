import { useSmartBI } from "@/contexts";

export default function SidebarWidget() {
  const { session, setChatDrawerOpen } = useSmartBI();
  const roleLabel = session?.sia_role_label || "Người dùng";

  return (
    <div className="mx-auto mb-5 rounded-2xl border border-gray-200 bg-gray-50 px-4 py-4 dark:border-gray-800 dark:bg-white/3">
      <div className="mb-2.5 flex items-center gap-2">
        <span className="size-2 rounded-full bg-emerald-500" />
        <span className="text-xs font-semibold text-gray-800 dark:text-white">
          {roleLabel}
        </span>
      </div>
      <button
        type="button"
        onClick={() => setChatDrawerOpen(true)}
        className="flex w-full items-center justify-center rounded-lg bg-brand-500 px-3 py-2 text-xs font-semibold text-white transition hover:bg-brand-600"
      >
        Tra cứu nhanh số liệu →
      </button>
    </div>
  );
}
