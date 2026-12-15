import { Button } from "@/components/ui/button";
import { useTranslations } from "@/i18n";
import { DownloadIcon } from "@/icons";
import { useState } from "react";

export function AssistantExcelDownload({
  logId,
  asking,
  onRefresh,
}: {
  logId: number;
  asking: boolean;
  onRefresh: () => Promise<void>;
}) {
  const t = useTranslations("siaAssistantExport");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [missing, setMissing] = useState(false);

  async function download() {
    if (busy) return;
    setBusy(true);
    setError("");
    setMissing(false);
    try {
      const response = await fetch(`/api/sia/assistant/${logId}/excel/`, {
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!response.ok) {
        if (response.status === 404) {
          setMissing(true);
          setError(t("missing"));
          return;
        }
        setError(
          t(
            response.status === 401
              ? "sessionError"
              : response.status === 403
                ? "accessError"
                : "downloadError",
          ),
        );
        return;
      }
      if (
        !response.headers.get("content-type")?.includes("spreadsheetml.sheet")
      ) {
        setError(t("downloadError"));
        return;
      }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `MartVi_Insight_Hoi_Dap_${logId}.xlsx`;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      setError(t("downloadError"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-3 space-y-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <Button
          type="button"
          className="bg-emerald-700 font-semibold text-white hover:bg-emerald-800 focus-visible:ring-emerald-500/40 dark:bg-emerald-700 dark:hover:bg-emerald-600"
          size="sm"
          disabled={busy}
          onClick={() => void download()}
        >
          <DownloadIcon aria-hidden="true" className="size-4" />
          {t(busy ? "downloading" : "download")}
        </Button>
        <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
          {t("contents")}
        </p>
      </div>
      {error && (
        <p role="alert" className="text-xs text-red-700 dark:text-red-300">
          {error}
        </p>
      )}
      {missing && (
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={asking}
          onClick={() =>
            void onRefresh().catch(() => setError(t("refreshError")))
          }
        >
          {t("refresh")}
        </Button>
      )}
    </div>
  );
}
