import { BrandMark } from "@/components/shared/sia-ui";
import { Outlet } from "react-router";
import ThemeToggler from "./theme-toggler";

const CAPABILITY_ROWS = [
  {
    scope: "Phân tích Doanh số & Vòng quay kho",
    desc: "Theo dõi doanh thu thuần, biên lợi nhuận gộp, ngày tồn kho và hàng chậm luân chuyển theo từng điểm bán.",
  },
  {
    scope: "Đề xuất nhập hàng & Phân nhóm hàng hóa",
    desc: "Tính toán tồn kho an toàn, ngưỡng đặt hàng lại và tự động làm tròn số lượng theo quy cách nhà cung cấp.",
  },
  {
    scope: "Phát hiện bất thường & Cảnh báo sớm",
    desc: "Nhận diện biến động doanh số đột biến, nguy cơ đứt hàng hoặc tồn kho vượt ngưỡng an toàn theo thời gian thực.",
  },
  {
    scope: "Phân quyền người dùng & Tách biệt dữ liệu 1–1",
    desc: "Chủ cửa hàng xem dữ liệu được cấp quyền. Quản trị viên theo dõi toàn hệ thống.",
  },
];

export default function AuthLayout() {
  return (
    <div className="min-h-screen bg-white text-slate-900 selection:bg-brand-500/20 selection:text-brand-900 dark:bg-[#0B1120] dark:text-white dark:selection:bg-brand-400/25 dark:selection:text-white">
      <div className="grid min-h-screen w-full lg:grid-cols-[minmax(460px,46%)_1fr]">
        <div className="flex min-h-screen flex-col justify-between px-6 py-7 sm:px-10 lg:px-14">
          <header className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-brand-500 text-white shadow-theme-xs">
                <BrandMark className="size-4.5" />
              </span>
              <div className="min-w-0">
                <span className="block text-base leading-tight font-bold tracking-tight text-slate-900 dark:text-white">
                  MartVi Insight
                </span>
                <span className="block truncate text-xs text-slate-600 dark:text-slate-400">
                  Phân tích Bán hàng & Tồn kho
                </span>
              </div>
            </div>
            <ThemeToggler />
          </header>

          <main className="my-auto py-8">
            <Outlet />
          </main>

          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200/80 pt-4 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
            <span>Hệ thống Phân tích & Quản trị Bán lẻ MartVi Insight</span>
            <span className="tabular-nums">
              Đăng nhập bằng email và mật khẩu
            </span>
          </footer>
        </div>

        <aside
          aria-label="Giới thiệu năng lực hệ thống MartVi Insight"
          className="relative hidden flex-col justify-between overflow-hidden bg-[#0F172A] px-12 py-12 text-white lg:flex xl:px-16 dark:border-s dark:border-slate-700/80 dark:bg-[#131E35]"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,rgba(148,163,184,0.06)_1px,transparent_1px),linear-gradient(to_bottom,rgba(148,163,184,0.06)_1px,transparent_1px)] bg-[size:36px_36px]"
          />

          <div className="relative z-1 my-auto max-w-xl">
            <h2 className="text-2xl leading-snug font-bold tracking-tight text-white xl:text-[26px]">
              Điều hành tồn kho, dự báo nhu{"\u00A0"}cầu và kế{"\u00A0"}hoạch
              nhập{"\u00A0"}hàng trên một nền{"\u00A0"}tảng thống{"\u00A0"}nhất
            </h2>
            <p className="mt-3 max-w-[62ch] text-sm leading-relaxed text-slate-300">
              Chuẩn hóa luồng dữ liệu từ điểm bán đến bộ phận mua hàng, giúp
              kiểm soát vốn tồn kho và duy trì tỷ lệ đáp ứng hàng hóa ổn định
              trên toàn chuỗi.
            </p>

            <dl className="mt-8 divide-y divide-slate-800/90 border-y border-slate-800/90 dark:divide-slate-700/70 dark:border-slate-700/70">
              {CAPABILITY_ROWS.map((row) => (
                <div key={row.scope} className="py-4">
                  <dt className="text-sm font-semibold text-white">
                    {row.scope}
                  </dt>
                  <dd className="mt-1 max-w-[64ch] text-xs leading-relaxed text-slate-300">
                    {row.desc}
                  </dd>
                </div>
              ))}
            </dl>
          </div>

          <div className="relative z-1 flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-slate-800/90 pt-5 text-xs text-slate-300 tabular-nums dark:border-slate-700/70">
            <span>4 nhóm vai trò nghiệp vụ</span>
            <span aria-hidden="true" className="text-slate-500">
              ·
            </span>
            <span>Chu kỳ dự báo 8 tuần</span>
            <span aria-hidden="true" className="text-slate-500">
              ·
            </span>
            <span>5 khung dữ liệu chuẩn hóa</span>
          </div>
        </aside>
      </div>
    </div>
  );
}
