import { useTheme } from "@/contexts";
import {
  formatDataColumnLabel,
  formatNum,
  formatShortDate,
  formatVnd,
  type ChartSpec,
} from "@/services/smartbi-api";
import { useId } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";

const COLORS = [
  "#0F766E",
  "#0284C7",
  "#10B981",
  "#D97706",
  "#7C3AED",
  "#E11D48",
];

function toNum(v: unknown): number {
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : 0;
}

function formatCompactAxis(val: number, isCurrency: boolean): string {
  const abs = Math.abs(val);
  if (abs >= 1_000_000_000) {
    return `${(val / 1_000_000_000).toFixed(1).replace(/\.0$/, "")}tỷ`;
  }
  if (abs >= 1_000_000) {
    return `${(val / 1_000_000).toFixed(1).replace(/\.0$/, "")}tr`;
  }
  if (abs >= 1_000) {
    return `${Number((val / 1_000).toFixed(2))}k`;
  }
  return isCurrency ? `${Math.round(val)}` : formatNum(val, 0);
}

function useChartTheme() {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  return {
    isDark,
    axisColor: isDark ? "#94A3B8" : "#64748B",
    gridColor: isDark ? "#1E293B" : "#E2E8F0",
    tooltipStyle: {
      borderRadius: 12,
      border: `1px solid ${isDark ? "#334155" : "#E2E8F0"}`,
      backgroundColor: isDark ? "#0F172A" : "#FFFFFF",
      color: isDark ? "#F8FAFC" : "#0F172A",
      fontSize: 12,
      boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.12)",
    } as React.CSSProperties,
    labelStyle: {
      color: isDark ? "#CBD5E1" : "#334155",
      fontWeight: 600,
      marginBottom: 4,
    } as React.CSSProperties,
  };
}

export function SmartBITrendChart({
  data,
  xKey,
  series,
  height,
  isCurrency = true,
}: {
  data: Record<string, unknown>[];
  xKey: string;
  series: { key: string; name: string; color?: string }[];
  height?: number;
  isCurrency?: boolean;
}) {
  const uid = useId().replace(/:/g, "");
  const ct = useChartTheme();

  if (!data.length) {
    return (
      <p className="py-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Chưa có dữ liệu chuỗi thời gian trong kỳ đã chọn.
      </p>
    );
  }

  series = series.filter((item) => data.some((r) => r[item.key] != null));
  const chartData = data.map((r) => {
    const row: Record<string, string | number | null> = {
      __label: formatShortDate(String(r[xKey] || "")),
    };
    for (const s of series) {
      row[s.key] = r[s.key] == null ? null : Math.round(toNum(r[s.key]));
    }
    return row;
  });

  const palette = series.map(
    (s, idx) => s.color || COLORS[idx % COLORS.length],
  );

  return (
    <div
      style={{
        width: "100%",
        height: height ?? "clamp(200px, calc(100dvh - 580px), 340px)",
      }}
    >
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={chartData}
          margin={{ top: 10, right: 14, left: 4, bottom: 2 }}
        >
          <defs>
            {series.map((s, idx) => (
              <linearGradient
                key={s.key}
                id={`grad-${uid}-${idx}`}
                x1="0"
                y1="0"
                x2="0"
                y2="1"
              >
                <stop offset="5%" stopColor={palette[idx]} stopOpacity={0.24} />
                <stop offset="95%" stopColor={palette[idx]} stopOpacity={0.0} />
              </linearGradient>
            ))}
          </defs>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke={ct.gridColor}
            vertical={false}
          />
          <XAxis
            dataKey="__label"
            tick={{ fontSize: 11, fill: ct.axisColor }}
            axisLine={false}
            tickLine={false}
            minTickGap={18}
          />
          <YAxis
            tick={{ fontSize: 11, fill: ct.axisColor }}
            axisLine={false}
            tickLine={false}
            width={56}
            tickFormatter={(v) => formatCompactAxis(Number(v), isCurrency)}
          />
          <Tooltip
            contentStyle={ct.tooltipStyle}
            labelStyle={ct.labelStyle}
            formatter={(val: unknown, name: unknown) => [
              isCurrency ? formatVnd(toNum(val)) : formatNum(toNum(val), 2),
              String(name ?? ""),
            ]}
          />
          {series.length > 1 && (
            <Legend
              verticalAlign="top"
              align="left"
              iconType="circle"
              wrapperStyle={{ fontSize: 12, paddingBottom: 8 }}
            />
          )}
          {series.map((s, idx) => (
            <Area
              key={s.key}
              type="monotone"
              dataKey={s.key}
              name={s.name}
              stroke={palette[idx]}
              strokeWidth={2.3}
              fill={`url(#grad-${uid}-${idx})`}
              activeDot={{
                r: 5,
                strokeWidth: 2,
                stroke: ct.isDark ? "#0F172A" : "#FFFFFF",
              }}
              animationDuration={450}
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function SmartBIDonutChart({
  data,
  labelKey,
  valueKey,
  height = 300,
  showLegend = true,
}: {
  data: Record<string, unknown>[];
  labelKey: string;
  valueKey: string;
  height?: number;
  showLegend?: boolean;
}) {
  const ct = useChartTheme();
  const items = data
    .map((r, idx) => ({
      name: String(r[labelKey] || "Khác"),
      value: Math.max(0, Math.round(toNum(r[valueKey]))),
      color: COLORS[idx % COLORS.length],
    }))
    .filter((i) => i.value > 0);

  const total = items.reduce((a, b) => a + b.value, 0);
  if (!items.length || total <= 0) {
    return (
      <p className="py-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Chưa có dữ liệu cơ cấu tỷ trọng.
      </p>
    );
  }

  const pieHeight = Math.max(190, Math.min(230, height - 80));

  return (
    <div className="flex flex-col">
      <div style={{ width: "100%", height: pieHeight }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={items}
              dataKey="value"
              nameKey="name"
              innerRadius={56}
              outerRadius={84}
              paddingAngle={2.5}
              stroke={ct.isDark ? "#0F172A" : "#FFFFFF"}
              strokeWidth={2}
              animationDuration={450}
            >
              {items.map((entry, idx) => (
                <Cell key={idx} fill={entry.color} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={ct.tooltipStyle}
              formatter={(val: unknown, name: unknown) => {
                const n = toNum(val);
                const pct = ((n / total) * 100).toFixed(1);
                return [`${formatVnd(n)} (${pct}%)`, String(name ?? "")];
              }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>

      {showLegend && (
        <div className="mt-2 space-y-1.5 text-xs">
          {items.map((item) => {
            const pct = ((item.value / total) * 100).toFixed(1);
            return (
              <div
                key={item.name}
                className="flex items-center justify-between gap-2"
              >
                <div className="flex min-w-0 items-center gap-2">
                  <span
                    className="size-2.5 shrink-0 rounded-full"
                    style={{ backgroundColor: item.color }}
                  />
                  <span className="truncate text-slate-700 dark:text-slate-300">
                    {item.name}
                  </span>
                </div>
                <span className="shrink-0 font-semibold text-slate-900 tabular-nums dark:text-white">
                  {formatVnd(item.value)}{" "}
                  <span className="font-normal text-slate-400">({pct}%)</span>
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function SmartBIBarChart({
  data,
  xKey,
  series,
  height,
  isCurrency = true,
}: {
  data: Record<string, unknown>[];
  xKey: string;
  series: { key: string; name: string; color?: string }[];
  height?: number;
  isCurrency?: boolean;
}) {
  const ct = useChartTheme();
  if (!data.length) {
    return (
      <p className="py-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Chưa có dữ liệu so sánh cột.
      </p>
    );
  }

  const rows = data.slice(0, 12).map((r) => {
    const raw = String(r[xKey] || "");
    const label = /^\d{4}-\d{2}-\d{2}$/.test(raw) ? formatShortDate(raw) : raw;
    const item: Record<string, string | number> = { __label: label };
    for (const s of series) {
      item[s.key] = Math.round(toNum(r[s.key]) * 100) / 100;
    }
    return item;
  });

  return (
    <div
      style={{
        width: "100%",
        height: height ?? "clamp(200px, calc(100dvh - 580px), 340px)",
      }}
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={rows}
          margin={{ top: 10, right: 12, left: 4, bottom: 2 }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            stroke={ct.gridColor}
            vertical={false}
          />
          <XAxis
            dataKey="__label"
            tick={{ fontSize: 11, fill: ct.axisColor }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fontSize: 11, fill: ct.axisColor }}
            axisLine={false}
            tickLine={false}
            width={56}
            tickFormatter={(v) => formatCompactAxis(Number(v), isCurrency)}
          />
          <Tooltip
            cursor={{
              fill: ct.isDark
                ? "rgba(148,163,184,0.08)"
                : "rgba(15,118,110,0.06)",
            }}
            contentStyle={ct.tooltipStyle}
            labelStyle={ct.labelStyle}
            formatter={(val: unknown, name: unknown) => [
              isCurrency ? formatVnd(toNum(val)) : formatNum(toNum(val), 2),
              String(name ?? ""),
            ]}
          />
          {series.length > 1 && (
            <Legend
              verticalAlign="top"
              align="left"
              iconType="circle"
              wrapperStyle={{ fontSize: 12, paddingBottom: 8 }}
            />
          )}
          {series.map((s, idx) => (
            <Bar
              key={s.key}
              dataKey={s.key}
              name={s.name}
              fill={s.color || COLORS[idx % COLORS.length]}
              radius={[6, 6, 0, 0]}
              maxBarSize={44}
              animationDuration={450}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function SmartBIScatterChart({
  points,
  xLabel,
  yLabel,
  yIsCurrency = false,
  height = 330,
}: {
  points: { label: string; x: number; y: number; group: string }[];
  xLabel: string;
  yLabel: string;
  yIsCurrency?: boolean;
  height?: number;
}) {
  const ct = useChartTheme();
  if (!points.length) {
    return (
      <p className="py-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Chưa có dữ liệu biểu đồ phân tán.
      </p>
    );
  }

  const groups = Array.from(new Set(points.map((p) => p.group)));

  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 12, right: 16, left: 8, bottom: 12 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={ct.gridColor} />
          <XAxis
            type="number"
            dataKey="x"
            name={xLabel}
            tick={{ fontSize: 11, fill: ct.axisColor }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            type="number"
            dataKey="y"
            name={yLabel}
            tick={{ fontSize: 11, fill: ct.axisColor }}
            axisLine={false}
            tickLine={false}
            width={58}
            tickFormatter={(v) => formatCompactAxis(Number(v), yIsCurrency)}
          />
          <ZAxis range={[65, 65]} />
          <Tooltip
            contentStyle={ct.tooltipStyle}
            formatter={(val: unknown, name: unknown) => [
              name === yLabel && yIsCurrency
                ? formatVnd(toNum(val))
                : formatNum(toNum(val), 2),
              String(name ?? ""),
            ]}
          />
          <Legend
            verticalAlign="top"
            align="left"
            iconType="circle"
            wrapperStyle={{ fontSize: 12, paddingBottom: 6 }}
          />
          {groups.map((g, idx) => (
            <Scatter
              key={g}
              name={g}
              data={points.filter((p) => p.group === g)}
              fill={COLORS[idx % COLORS.length]}
              animationDuration={450}
            />
          ))}
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  );
}

export function SmartBIForecastChart({
  history,
  forecast,
  isCurrency = true,
  height = 330,
}: {
  history: { date: string; actual: number }[];
  forecast: {
    date: string;
    predicted: number;
    lower_bound: number;
    upper_bound: number;
  }[];
  isCurrency?: boolean;
  height?: number;
}) {
  const uid = useId().replace(/:/g, "");
  const ct = useChartTheme();
  const histSlice = history.slice(-30);

  if (!histSlice.length && !forecast.length) {
    return (
      <p className="py-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Chưa đủ dữ liệu lịch sử để hiển thị dự báo.
      </p>
    );
  }

  const chartData = [
    ...histSlice.map((h, idx) => ({
      label: formatShortDate(h.date),
      actual: Math.round(h.actual),
      predicted: idx === histSlice.length - 1 ? Math.round(h.actual) : null,
      upper_bound: null as number | null,
      lower_bound: null as number | null,
    })),
    ...forecast.map((f) => ({
      label: formatShortDate(f.date),
      actual: null as number | null,
      predicted: Math.round(f.predicted),
      upper_bound: Math.round(f.upper_bound),
      lower_bound: Math.round(f.lower_bound),
    })),
  ];

  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart
          data={chartData}
          margin={{ top: 10, right: 14, left: 4, bottom: 2 }}
        >
          <defs>
            <linearGradient id={`fcBand-${uid}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#0284C7" stopOpacity={0.22} />
              <stop offset="95%" stopColor="#0284C7" stopOpacity={0.03} />
            </linearGradient>
          </defs>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke={ct.gridColor}
            vertical={false}
          />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 11, fill: ct.axisColor }}
            axisLine={false}
            tickLine={false}
            minTickGap={18}
          />
          <YAxis
            tick={{ fontSize: 11, fill: ct.axisColor }}
            axisLine={false}
            tickLine={false}
            width={56}
            tickFormatter={(v) => formatCompactAxis(Number(v), isCurrency)}
          />
          <Tooltip
            contentStyle={ct.tooltipStyle}
            labelStyle={ct.labelStyle}
            formatter={(val: unknown, name: unknown) => [
              val === null || val === undefined
                ? "—"
                : isCurrency
                  ? formatVnd(toNum(val))
                  : formatNum(toNum(val), 1),
              String(name ?? ""),
            ]}
          />
          <Legend
            verticalAlign="top"
            align="left"
            iconType="circle"
            wrapperStyle={{ fontSize: 12, paddingBottom: 8 }}
          />
          <Area
            type="monotone"
            dataKey="upper_bound"
            name="Cận trên tin cậy (P90)"
            fill={`url(#fcBand-${uid})`}
            stroke="#7DD3FC"
            strokeWidth={1.2}
            strokeDasharray="3 3"
            animationDuration={450}
          />
          <Line
            type="monotone"
            dataKey="lower_bound"
            name="Cận dưới tin cậy (P10)"
            stroke="#93C5FD"
            strokeWidth={1.2}
            strokeDasharray="3 3"
            dot={false}
            animationDuration={450}
          />
          <Line
            type="monotone"
            dataKey="actual"
            name="Thực tế lịch sử"
            stroke="#0F766E"
            strokeWidth={2.6}
            dot={{ r: 3, fill: "#0F766E" }}
            activeDot={{ r: 5 }}
            animationDuration={450}
          />
          <Line
            type="monotone"
            dataKey="predicted"
            name="Dự báo điểm (P50)"
            stroke="#0284C7"
            strokeWidth={2.5}
            strokeDasharray="5 4"
            dot={{ r: 3, fill: "#0284C7" }}
            activeDot={{ r: 5 }}
            animationDuration={450}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export function SmartBIWaterfallChart({
  steps,
  height = 320,
}: {
  steps: {
    label: string;
    type: "total" | "increase" | "decrease";
    start: number;
    end: number;
    delta: number;
  }[];
  height?: number;
}) {
  const ct = useChartTheme();
  if (!steps.length) {
    return (
      <p className="py-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Chưa có dữ liệu biểu đồ thác nước đóng góp.
      </p>
    );
  }

  const rows = steps.slice(0, 12).map((s) => {
    const low = Math.min(s.start, s.end);
    const span = Math.max(0, Math.abs(s.end - s.start));
    const fill =
      s.type === "total"
        ? "#0284C7"
        : s.type === "increase"
          ? "#0F766E"
          : "#E11D48";
    return {
      label: s.label,
      base: low,
      value: span,
      delta: s.delta,
      end: s.end,
      fill,
    };
  });

  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={rows}
          margin={{ top: 10, right: 12, left: 4, bottom: 2 }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            stroke={ct.gridColor}
            vertical={false}
          />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 11, fill: ct.axisColor }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fontSize: 11, fill: ct.axisColor }}
            axisLine={false}
            tickLine={false}
            width={56}
            tickFormatter={(v) => formatCompactAxis(Number(v), true)}
          />
          <Tooltip
            contentStyle={ct.tooltipStyle}
            labelStyle={ct.labelStyle}
            formatter={(val: unknown, name: unknown) => {
              if (name === "__base") return [null, null];
              return [formatVnd(toNum(val)), "Giá trị đóng góp"];
            }}
          />
          <Bar
            dataKey="base"
            name="__base"
            stackId="wf"
            fill="transparent"
            isAnimationActive={false}
          />
          <Bar
            dataKey="value"
            name="Đóng góp"
            stackId="wf"
            radius={[6, 6, 0, 0]}
            maxBarSize={44}
            animationDuration={450}
          >
            {rows.map((entry, idx) => (
              <Cell key={idx} fill={entry.fill} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function SmartBIDynamicChart({ spec }: { spec: ChartSpec }) {
  if (spec.chart_type === "forecast_line") {
    const history = spec.data
      .filter((r) => r.actual !== null && r.actual !== undefined)
      .map((r) => ({ date: String(r.label || ""), actual: toNum(r.actual) }));
    const forecast = spec.data
      .filter((r) => r.predicted !== null && r.predicted !== undefined)
      .map((r) => ({
        date: String(r.label || ""),
        predicted: toNum(r.predicted),
        lower_bound: toNum(r.lower ?? r.predicted),
        upper_bound: toNum(r.upper ?? r.predicted),
      }));
    return <SmartBIForecastChart history={history} forecast={forecast} />;
  }
  if (spec.chart_type === "donut") {
    return (
      <SmartBIDonutChart
        data={spec.data}
        labelKey={spec.x_key || "category"}
        valueKey={spec.value_key || "net_revenue"}
      />
    );
  }
  if (spec.chart_type === "scatter") {
    return (
      <SmartBIScatterChart
        points={spec.data.map((r) => ({
          label: String(r.label || ""),
          x: toNum(r.x),
          y: toNum(r.y),
          group: String(r.group || "Nhóm"),
        }))}
        xLabel={spec.x_label || "Trục X"}
        yLabel={spec.y_label || "Trục Y"}
        yIsCurrency={spec.unit === "VNĐ"}
      />
    );
  }
  if (spec.chart_type === "waterfall") {
    return (
      <SmartBIWaterfallChart
        steps={spec.data.map((r) => ({
          label: String(r.label || ""),
          type:
            r.type === "increase" || r.type === "decrease" ? r.type : "total",
          start: toNum(r.start),
          end: toNum(r.end),
          delta: toNum(r.delta),
        }))}
      />
    );
  }
  const isCurrencyUnit = !spec.unit || spec.unit === "VNĐ";
  const mappedSeries = spec.series?.map((s) => ({
    ...s,
    name: formatDataColumnLabel(s.name),
  }));
  if (spec.chart_type === "bar") {
    return (
      <SmartBIBarChart
        data={spec.data}
        xKey={spec.x_key || "store_code"}
        isCurrency={isCurrencyUnit}
        series={mappedSeries || [{ key: "net_revenue", name: "Giá trị" }]}
      />
    );
  }
  return (
    <SmartBITrendChart
      data={spec.data}
      xKey={spec.x_key || "date"}
      isCurrency={isCurrencyUnit}
      series={mappedSeries || [{ key: "net_revenue", name: "Doanh thu thuần" }]}
    />
  );
}
