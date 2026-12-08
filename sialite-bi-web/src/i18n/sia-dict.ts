import { useCallback } from "react";
import { useLocale } from "./hooks";
import type { Locale } from "./routing";

const VI_TO_EN_EXACT: Record<string, string> = {
  // Brand & Sidebar
  "Bán hàng & Tồn kho": "Sales & Inventory",
  "Phân tích Bán hàng & Tồn kho": "Sales & Inventory Analytics",
  "Phân tích & Kế hoạch": "Analytics & Planning",
  "Giám sát & Báo cáo": "Monitoring & Reports",
  "Quản trị": "Administration",
  "Tổng quan": "Overview",
  "Bán hàng": "Sales",
  "Tồn kho": "Inventory",
  "Dự báo nhu cầu": "Demand Forecast",
  "Đề xuất đặt hàng": "Replenishment",
  "Phân nhóm ABC/XYZ": "ABC/XYZ Matrix",
  "Cảnh báo vận hành": "Operational Alerts",
  "Tra cứu số liệu": "AI Data Assistant",
  "Báo cáo & Xuất file": "Reports & Exports",
  "Tài khoản cá nhân": "My Account",
  "Người dùng & Tham số": "Users & Parameters",
  "Dữ liệu & Tích hợp": "Data & Integration",

  // Roles & UserDropdown
  "Quản lý chuỗi": "Chain Manager",
  "Chủ cửa hàng": "Store Owner",
  "Quản trị hệ thống": "System Admin",
  "Nhân viên kế hoạch": "Supply Planner",
  "Cửa hàng trưởng": "Store Manager",
  "Quản lý": "Manager",
  "Người dùng": "User",
  "Thông tin tài khoản": "Account Profile",
  "Quản trị Người dùng & Tham số": "Users & System Parameters",
  "Ngôn ngữ": "Language",
  "Đăng xuất": "Sign out",
  "Toàn hệ thống": "System-wide",
  "Toàn chuỗi": "All Stores",
  "Chưa gán": "Unassigned",

  // Auth / Sign-In
  "Đăng nhập hệ thống": "System Sign In",
  "Đăng nhập": "Sign In",
  "Đăng nhập Chủ cửa hàng": "Sign In as Store Owner",
  "Đăng nhập Quản trị hệ thống": "Sign In as System Admin",
  "Chọn đúng phạm vi truy cập bên dưới rồi nhập tài khoản Gmail của bạn.":
    "Select your access scope below, then sign in with your Gmail account.",
  "Phạm vi 1 cửa hàng": "Single Store",
  "Xem doanh số, tồn kho & dự báo riêng cửa hàng mình":
    "View sales, inventory & forecasts for your own store",
  "Giám sát tất cả cửa hàng, tài khoản & dữ liệu":
    "Monitor all stores, user accounts & system data",
  "Tài khoản Gmail": "Gmail Account",
  "Mật khẩu": "Password",
  "Nhập mật khẩu của bạn": "Enter your password",
  "Quên mật khẩu?": "Forgot password?",
  "Đang xác thực…": "Signing in…",
  "Quay lại đăng nhập": "Back to Sign In",
  "Hiện mật khẩu": "Show password",
  "Ẩn mật khẩu": "Hide password",
  "Hệ thống Phân tích & Quản trị Bán lẻ SIA-Lite":
    "SIA-Lite Retail Analytics & Management Platform",
  "Xác thực Gmail · Cô lập dữ liệu 1–1 theo cửa hàng":
    "Gmail Auth · 1-to-1 Store Data Isolation",
  "Phân tích Doanh số & Vòng quay kho": "Sales & Inventory Turnover Analytics",
  "Dự báo nhu cầu 8 tuần & Đề xuất nhập hàng":
    "8-Week Demand Forecast & Replenishment",
  "Phát hiện bất thường & Cảnh báo sớm": "Anomaly Detection & Early Alerts",
  "Phân quyền người dùng & Tách biệt dữ liệu 1–1":
    "Role-Based Access & 1-to-1 Store Isolation",
  "Mỗi Gmail gắn với một cửa hàng độc lập để bảo mật số liệu, đồng thời Quản trị hệ thống giám sát toàn bộ cửa hàng tập trung.":
    "Each Gmail maps to an isolated store for data privacy, while System Admins oversee all stores centrally.",
  "Theo dõi doanh thu thuần, biên lợi nhuận gộp, ngày tồn kho (DOH) và hàng chậm luân chuyển theo từng điểm bán.":
    "Track net revenue, gross margin, days of inventory on hand (DOH), and slow-moving stock per store.",
  "Tính toán tồn kho an toàn, ngưỡng đặt hàng lại (ROP) và tự động làm tròn số lượng theo quy cách nhà cung cấp.":
    "Calculate safety stock, reorder point (ROP), and automatically round quantities by supplier MOQ & pack size.",
  "Nhận diện biến động doanh số đột biến, nguy cơ đứt hàng hoặc tồn kho vượt ngưỡng an toàn theo thời gian thực.":
    "Detect sudden sales spikes/drops, stockout risks, and excess inventory in real time.",
  "Đang kiểm tra phiên đăng nhập SIA-Lite…": "Verifying SIA-Lite session…",

  // Header & Notifications
  "Tra cứu nhanh số liệu (Ctrl+K)…": "Quick data lookup (Ctrl+K)…",
  "Đóng mở thanh điều hướng": "Toggle navigation sidebar",
  "Mở thanh công cụ": "Open toolbar",
  "Chuyển sang giao diện sáng": "Switch to light mode",
  "Chuyển sang giao diện tối": "Switch to dark mode",
  "Giao diện sáng": "Light mode",
  "Giao diện tối": "Dark mode",
  "Thông báo": "Notifications",
  "Đánh dấu toàn bộ đã đọc": "Mark all as read",
  "Đánh dấu là đã đọc": "Mark as read",
  "Đánh dấu là chưa đọc": "Mark as unread",
  "Báo cáo sự cố cho Đội ngũ phụ trách Thông báo":
    "Report issue to Notification Team",
  "Báo cáo sự cố thông báo": "Report Notification Issue",
  "Xem toàn bộ Thông báo & Cảnh báo": "View all Notifications & Alerts",
  "Hiện không có thông báo nào.": "No notifications at the moment.",

  // Filter Bar & Search Controls
  "Dữ liệu phân tích": "Analytics Dataset",
  "Dữ liệu chuẩn 400 ngày": "Standard 400-day dataset",
  "Hôm qua": "Yesterday",
  "7 ngày": "7 days",
  "30 ngày": "30 days",
  "Tháng này": "This month",
  "Năm nay": "This year",
  "Tùy chọn": "Custom",
  "Cửa hàng": "Store",
  "Ngành hàng": "Category",
  "Nguồn dữ liệu": "Data Source",
  "Từ ngày": "From Date",
  "Đến ngày": "To Date",
  "Áp dụng": "Apply",
  "Đang lọc…": "Filtering…",
  "Đặt lại": "Reset",
  "Tất cả cửa hàng trong quyền": "All permitted stores",
  "Tất cả ngành hàng": "All categories",
  "Tất cả Ngành hàng": "All Categories",
  "Tự động theo nguồn hoạt động": "Auto (Active source)",
  "Tìm nhanh trong bảng (mã, tên, cửa hàng, trạng thái…)":
    "Quick search table (code, name, store, status…)",
  "Tìm cửa hàng theo mã hoặc tên…": "Search store by code or name…",
  "Tìm sản phẩm theo mã SKU hoặc tên…": "Search product by SKU or name…",
  "Gõ để tìm kiếm…": "Type to search…",
  "Tìm kiếm…": "Search…",
  "Xóa tìm kiếm": "Clear search",
  "Xóa từ khóa": "Clear keyword",
  "Không tìm thấy kết quả phù hợp.": "No matching results found.",
  "Trang trước": "Previous page",
  "Trang tiếp theo": "Next page",

  // Page Headers & Subtitles
  "Tổng quan kinh doanh": "Executive Business Overview",
  "Phân tích bán hàng": "Sales Performance Analytics",
  "Phân tích tồn kho": "Inventory & Stock Health",
  "Dự báo nhu cầu 8 tuần": "8-Week Demand Forecast",
  "Phân nhóm hàng hóa ABC / XYZ": "ABC / XYZ Product Matrix",
  "Báo cáo tổng hợp": "Executive Summary Report",
  "Thông tin Tài khoản": "Account Profile & Security",
  "Quản trị Hệ thống & Phân quyền": "Users, Roles & Business Parameters",
  "Quản trị Người dùng, Tham số & Nhật ký": "Users, Parameters & Audit Logs",
  "Quản lý Dữ liệu & Tích hợp Hệ thống": "Data Management & System Integration",
  "Trợ lý Tra cứu Số liệu AI": "AI Data Assistant",
  "Tổng quan doanh thu, đơn hàng, tồn kho và cảnh báo vận hành":
    "Overview of revenue, orders, inventory, and operational alerts",
  "Phân tích doanh thu thuần, cùng kỳ năm trước, cơ cấu ngành hàng và hiệu suất mặt hàng":
    "Analyze net revenue, YoY trends, category mix, and SKU performance",
  "Theo dõi giá trị tồn kho, vòng quay, số ngày đủ bán (DOH) và cảnh báo sắp hết hàng":
    "Monitor ending stock value, inventory turnover, DOH, and low-stock alerts",
  "Đặt câu hỏi trực tiếp bằng tiếng Việt để tra cứu doanh thu, tồn kho, biểu đồ và nhận tư vấn vận hành.":
    "Ask naturally in English or Vietnamese to query revenue, inventory, charts, and operational insights.",

  // KPI Cards & Metrics
  "Doanh thu thuần": "Net Revenue",
  "Doanh thu gộp": "Gross Revenue",
  "Doanh thu thuần kỳ này": "Current Period Net Revenue",
  "Doanh thu thuần so với cùng kỳ năm trước": "Net Revenue vs. Prior Year",
  "Doanh thu thực tế": "Actual Revenue",
  "Số đơn hoàn tất": "Completed Orders",
  "Tổng đơn vị xuất bán": "Total Units Sold",
  "Giá trị đơn TB": "Average Order Value",
  "Giá trị đơn trung bình": "Average Order Value",
  "Doanh thu thuần / Số đơn": "Net Revenue / Orders",
  "Trên mỗi đơn hoàn tất": "Per completed order",
  "Lợi nhuận gộp": "Gross Profit",
  "Biên lợi nhuận gộp": "Gross Margin",
  "Biên LN": "Margin",
  "Biên gộp": "Gross Margin",
  "Giá trị tồn cuối kỳ": "Ending Inventory Value",
  "Giá trị Tồn kho cuối kỳ": "Ending Inventory Value",
  "Giá trị tồn kho cuối ngày": "End-of-Day Stock Value",
  "Giá trị tồn kho bình quân": "Average Inventory Value",
  "Giá trị tồn TB": "Avg Stock Value",
  "Giá trị vốn đọng": "Tied-up Capital",
  "Mặt hàng đang còn tồn": "In-Stock SKUs",
  "Tổng lượng tồn kho": "Total Stock Quantity",
  "Vòng quay hàng tồn kho": "Inventory Turnover",
  "Vòng quay kho": "Inventory Turnover",
  "Giá vốn / Tồn bình quân": "COGS / Avg Inventory",
  "Số ngày đủ bán": "Days of Inventory (DOH)",
  "Số ngày đủ bán (DOH)": "Days of Inventory (DOH)",
  "Tỷ lệ hết hàng": "Stockout Rate",
  "Tỷ lệ hết hàng · Stockout": "Stockout Rate",
  "Tỷ lệ mã chạm tồn 0": "Zero-Stock SKU Rate",
  "Cận hạn & Tỷ lệ hết hàng": "Expiring & Stockout Rate",
  "Mặt hàng chạm ngưỡng ROP": "SKUs Below ROP",
  "Tồn thực tế tại cửa hàng": "Actual Store Stock",
  "Tổng giá trị đề xuất đặt hàng": "Total Proposed Order Value",
  "Luồng trạng thái phê duyệt": "Approval Workflow Summary",
  "Lọc theo Nhà cung cấp": "Filter by Supplier",
  "Lọc theo Trạng thái duyệt": "Filter by Approval Status",
  "Tất cả Nhà cung cấp": "All Suppliers",
  "Tất cả trạng thái": "All Statuses",
  "So kỳ trước": "vs. Prior Period",
  "Cùng kỳ năm trước": "Prior Year (YoY)",
  "Tăng trưởng": "Growth",

  // Panels, Charts & Tables
  "Xuất Excel": "Export Excel",
  "Xuất PDF": "Export PDF",
  "Xuất CSV": "Export CSV",
  "Xuất Excel Đơn hàng NCC": "Export Supplier PO (Excel)",
  "Diễn biến Doanh thu thuần so với Cùng kỳ năm trước":
    "Net Revenue Trend vs. Prior Year",
  "Diễn biến doanh thu thuần": "Net Revenue Trend",
  "Danh sách Sản phẩm Doanh thu cao nhất": "Top Revenue Products",
  "Cảnh báo cần xử lý": "Actionable Alerts",
  "Doanh thu thuần theo Cửa hàng": "Net Revenue by Store",
  "Phân tích Drill-down: Ngành hàng → Sản phẩm SKU":
    "Drill-down Analysis: Category → SKU",
  "Nhấp vào một ngành hàng để đi sâu xem chi tiết SKU:":
    "Click a category to drill down into SKU details:",
  "Bản đồ nhiệt Doanh thu: Thứ trong tuần × Tháng":
    "Revenue Heatmap: Day of Week × Month",
  "Biểu đồ Thác nước Đóng góp Biến động Doanh thu":
    "Revenue Variance Waterfall Chart",
  "Phân rã mức tăng giảm doanh thu giữa hai kỳ theo từng ngành hàng":
    "Breakdown of period-over-period revenue change by category",
  "Xu hướng Số lượng Tồn kho so với Sản lượng Bán ra theo Thời gian":
    "Inventory Stock vs. Sales Volume Over Time",
  "Phân tích Tuổi tồn kho": "Inventory Aging Analysis",
  "Phân nhóm theo độ phủ ngày tồn DOH": "Grouped by Days of Inventory (DOH)",
  "Danh sách Mặt hàng Đang hết hàng & Sắp hết hàng (Tồn ≤ ROP)":
    "Out-of-Stock & Low-Stock Items (Stock ≤ ROP)",
  "Cảnh báo sớm kèm số ngày dự kiến cạn kệ để lập đề xuất bổ sung kịp thời":
    "Early stockout warnings with estimated days until depletion",
  "Hàng tồn đọng / Chậm luân chuyển (Slow-moving)":
    "Slow-Moving / Dead Stock",
  "Không phát sinh doanh số trong 90 ngày hoặc số ngày tồn vượt ngưỡng cấu hình":
    "No sales in 90 days or DOH exceeds configured threshold",
  "Danh sách Đề xuất Đặt hàng": "Replenishment Order Proposals",
  "Nhấp vào từng dòng để xem giải trình công thức SS, ROP, MOQ và lịch sử phê duyệt":
    "Click any row to inspect SS, ROP, MOQ formulas and approval history",
  "Mô phỏng Kiểm chứng Hiệu quả Chính sách Đặt hàng 13 Tuần":
    "13-Week Replenishment Policy Backtest Simulation",
  "Chi tiết Dự báo 8 Tuần tới & Điều chỉnh Kế hoạch":
    "8-Week Forecast Details & Planner Overrides",
  "Đối chứng Độ chính xác Backtest Cuốn chiếu 13 Tuần":
    "13-Week Rolling Backtest Accuracy Benchmark",
  "Lịch sử bán 26 tuần & dự báo 8 tuần tới":
    "26-Week Sales History & 8-Week Forecast",
  "Các yếu tố tác động đến dự báo": "Forecast Feature Attribution",
  "Độ chính xác Backtest 13 tuần · WAPE & Bias":
    "13-Week Backtest Accuracy · WAPE & Bias",
  "Tổng cầu dự báo P50 trong 8 tuần tới": "Total 8-Week P50 Forecast Demand",
  "Khoảng dự báo thấp P10, trung vị P50 và cao P90 theo đơn vị hàng":
    "P10 low, P50 median, and P90 high forecast intervals (units)",
  "Ma trận 9 ô kết hợp giá trị doanh thu ABC và độ biến động nhu cầu XYZ kèm chính sách tồn kho":
    "9-cell matrix combining ABC revenue share and XYZ demand volatility with inventory policies",
  "Luồng Xử lý Cảnh báo Tồn kho": "Inventory Alert Workflow",
  "Tự chuyển Đã giải quyết khi tồn vượt trên ROP":
    "Auto-resolves when stock rises above ROP",
  "Xác nhận thực tế Đúng hoặc Cảnh báo sai để hiệu chuẩn độ chính xác Precision":
    "Mark True Positive or False Positive to calibrate Precision",
  "Tỷ lệ phát hiện · Recall": "Detection Rate · Recall",
  "Độ chuẩn xác · Precision": "Precision Rate",
  "Bất thường mức Cao": "High-Severity Anomalies",
  "Bất thường KD": "Business Anomaly",
  "Nghi lỗi dữ liệu": "Suspected Data Error",
  "Đúng": "True Positive",
  "Cảnh báo sai": "False Positive",
  "Hồ sơ tài khoản đã đăng ký": "Registered Account Profile",
  "Đổi mật khẩu đăng nhập": "Change Login Password",
  "Cập nhật Thông tin Đăng ký & Email Xác thực":
    "Update Profile & Verified Email",
  "Nhật ký hoạt động gần đây của tài khoản": "Recent Account Activity Log",
  "Được cấp": "Granted",
  "Giới hạn": "Restricted",
  "Đổi email": "Change Email",
  "Quản lý cửa hàng": "Store Management",
  "Đơn vị / Phòng ban": "Department / Unit",
  "Phòng ban / Đơn vị công tác": "Department / Work Unit",
  "Họ và tên nhân sự": "Full Name",
  "Email hiện tại (đã khóa bảo vệ)": "Current Email (Protected)",
  "Số điện thoại liên hệ": "Contact Phone Number",
  "Email xác thực": "Verified Email",
  "Ngày cấp tài khoản": "Account Created",
  "Vai trò nghiệp vụ": "Business Role",
  "Quyền thao tác trên hệ thống": "System Permissions",
  "Cảnh báo sắp đứt tồn kho": "Low-Stock / Stockout Alerts",
  "Cảnh báo bất thường doanh số": "Sales Anomaly Alerts",
  "Chi tiết ghi nhận": "Recorded Details",
  "Loại thao tác": "Action Type",

  // Table Headers & Common Labels
  "Mã SKU": "SKU",
  "Mã sản phẩm (SKU)": "Product Code (SKU)",
  "Mã sản phẩm": "Product Code",
  "Mã SKU & Sản phẩm": "SKU & Product",
  "Mã cửa hàng": "Store Code",
  "Tên cửa hàng": "Store Name",
  "Ngày bán": "Sale Date",
  "Ngày tồn kho": "Snapshot Date",
  "Số đơn hàng": "Orders",
  "Số lượng bán": "Quantity Sold",
  "Số lượng trả": "Return Quantity",
  "Tồn cuối kỳ": "Closing Stock",
  "Tồn đầu kỳ": "Opening Stock",
  "Giá trị tồn": "Inventory Value",
  "Tên sản phẩm": "Product Name",
  "Sản phẩm": "Product",
  "Danh mục": "Category",
  "Cửa hàng / SKU": "Store / SKU",
  "SL bán": "Units Sold",
  "SL đề xuất": "Suggested Qty",
  "SL chốt đặt": "Final Order Qty",
  "Tồn hiện tại": "Current Stock",
  "Đang về": "In Transit",
  "Tồn + Đang về": "Stock + In Transit",
  "Dự kiến hết": "Est. Stockout",
  "Đủ bán": "Sufficient",
  "Trạng thái": "Status",
  "Tình trạng": "Condition",
  "Vai trò": "Role",
  "Cửa hàng được xem": "Permitted Stores",
  "Nhân sự & Tài khoản": "User & Account",
  "Ngày": "Date",
  "Tuần bắt đầu": "Week Start",
  "Mức độ": "Severity",
  "Mức lệch": "Deviation",
  "Giải thích": "Explanation",
  "Diễn giải": "Description",
  "Nội dung cảnh báo": "Alert Message",
  "Ghi chú / Lý do": "Notes / Reason",
  "Đánh giá": "Feedback",
  "Giá trị": "Value",
  "Tích lũy %": "Cumulative %",
  "Ô ABC/XYZ": "ABC/XYZ Cell",
  "Nhóm": "Class",
  "Gợi ý Chính sách": "Policy Recommendation",
  "Phương pháp dự báo": "Forecast Method",
  "Dự báo gốc P50": "Baseline P50",
  "Dự báo áp dụng": "Applied Forecast",
  "Dự báo điểm (P50)": "Point Forecast (P50)",
  "Cận dưới tin cậy (P10)": "Lower Bound (P10)",
  "Cận trên tin cậy (P90)": "Upper Bound (P90)",
  "P10 Thấp": "P10 Low",
  "P90 Cao": "P90 High",
  "Cao nhất": "Highest",
  "Thấp nhất": "Lowest",
  "Top cao nhất": "Top Performers",
  "Nhóm thấp nhất": "Lowest Performers",
  "5 mặt hàng": "5 items",
  "10 mặt hàng": "10 items",
  "20 mặt hàng": "20 items",
  "Hoạt động": "Active",
  "Đang hoạt động": "Active",
  "Hoạt động ổn định": "Healthy",
  "Đã khóa": "Locked",
  "Tạm khóa": "Suspended",
  "Nháp": "Draft",
  "Chờ duyệt": "Pending Approval",
  "Đã duyệt": "Approved",
  "Từ chối": "Rejected",
  "Mới phát sinh": "New",
  "Đã xem": "Acknowledged",
  "Đã xử lý": "Handled",
  "Đã giải quyết": "Resolved",
  "Khẩn cấp": "Critical",
  "Trung bình": "Medium",
  "Thấp": "Low",
  "ngày": "days",
  "vòng": "turns",
  "đơn vị": "units",
  "Chi tiết": "Details",
  "Đóng": "Close",
  "Lưu thông tin tài khoản": "Save Account Info",
  "Cập nhật mật khẩu": "Update Password",
  "Cập nhật": "Update",
  "Tạo mới hoặc Cập nhật Tài khoản": "Create or Update Account",
  "Danh sách Người dùng Nội bộ": "Internal Users Directory",
  "Nhấp vào một dòng để nạp thông tin lên biểu mẫu chỉnh sửa":
    "Click any row to load details into the editor form",
  "Nhật ký Hoạt động Hệ thống": "System Activity Audit Log",
  "Nhật ký Câu hỏi & Truy vấn Trợ lý AI": "AI Assistant Query Audit Log",
  "Hợp đồng tích hợp 3 web nội bộ (Đặc tả v0.74)":
    "3-Web Integration Contracts (Spec v0.74)",
  "1. Bán hàng tại quầy (5174)": "1. Counter POS (5174)",
  "2. Quản lý Kho (Inventory)": "2. Warehouse Management",
  "3. Phân tích nội bộ (5173)": "3. Internal Analytics (5173)",
  "Đang đồng bộ": "Syncing",
  "Chuẩn v0.74": "Spec v0.74",
  "Chỉ đọc (FR-23)": "Read-Only (FR-23)",
  "Dịch vụ xử lý phân tích": "Analytics Engine Service",
  "Trực tuyến": "Online",
  "Kho dữ liệu phân tích": "Analytics Data Store",
  "Tầng ngữ nghĩa bảo mật": "Secure Semantic Layer",
  "Phương thức đồng bộ": "Sync Mode",
  "Độc lập": "Standalone",
  "Đồng bộ tự động": "Auto-Sync",
  "Tài liệu OpenAPI ↗": "OpenAPI Docs ↗",
  "Khởi tạo Dataset 400 ngày": "Seed 400-Day Dataset",
  "Kiểm tra Định dạng & Nạp Dữ liệu CSV": "Validate & Import CSV Data",
  "Lịch sử Các lần Nạp & Kiểm định Dữ liệu": "Data Import & Validation History",
  "Mẫu CSV Bán hàng": "Sales CSV Template",
  "Mẫu CSV Tồn kho": "Inventory CSV Template",

  // Floating AI Chat Bubble & Assistant
  "Trợ lý AI SIA-Lite": "SIA-Lite AI Assistant",
  "Hỏi đáp nhanh doanh thu, tồn kho & vận hành":
    "Quick Q&A on revenue, inventory & operations",
  "Mở rộng ↗": "Expand ↗",
  "Mở toàn màn hình": "Open full screen",
  "Hỏi Trợ lý AI": "Ask AI Assistant",
  "Mở Trợ lý AI": "Open AI Assistant",
  "Đóng Trợ lý AI": "Close AI Assistant",
  "Đóng khung trợ lý AI": "Close AI assistant panel",
  "Hỏi ngay": "Ask now",
  "Đang trả lời…": "Replying…",
  "Đang tìm…": "Thinking…",
  "Hỏi bất cứ điều gì về doanh thu, tồn kho, top sản phẩm, đề xuất đặt hàng...":
    "Ask anything about revenue, inventory, top products, or replenishment…",
  "Doanh thu & Tăng trưởng": "Revenue & Growth",
  "Sản phẩm & Cửa hàng": "Products & Stores",
  "Cảnh báo Tồn kho": "Inventory Alerts",
  "Kế hoạch Đặt hàng": "Replenishment Plan",
  "Doanh thu thuần hôm qua?": "What was yesterday's net revenue?",
  "DT tháng này so với cùng kỳ năm ngoái?":
    "This month's revenue vs. last year?",
  "doanh thu nganh do uong tuan truoc": "Beverage category revenue last week",
  "Top 10 sản phẩm bán chạy tháng này": "Top 10 best-selling products this month",
  "Còn cửa hàng CH02 thì sao?": "What about store CH02?",
  "Bao nhiêu SKU nhóm A đang hết hàng hoặc sắp hết hàng?":
    "How many Class A SKUs are out of stock or low?",
  "SKU nào không bán được trong 90 ngày?":
    "Which SKUs had zero sales in the last 90 days?",
  "Tuần này cần đặt những mặt hàng nào từ nhà cung cấp NCC01?":
    "Which items should we order from supplier NCC01 this week?",
  "Bắt đầu hội thoại với Trợ lý AI": "Start a conversation with AI Assistant",
  "Nhập câu hỏi tự nhiên bên dưới hoặc chọn nhanh một gợi ý để nhận phân tích tức thì.":
    "Type a question below or pick a quick prompt for instant analysis.",
};

export function translateSiaText(text: string, locale: Locale): string {
  if (locale !== "en" || !text) return text;
  const trimmed = text.trim();
  if (!trimmed) return text;

  const exact = VI_TO_EN_EXACT[trimmed];
  if (exact) return text.replace(trimmed, exact);

  // Dynamic patterns
  let out = trimmed;

  const foundMatch = out.match(/^Tìm thấy (\d+) \/ (\d+) dòng$/);
  if (foundMatch) return `Found ${foundMatch[1]} / ${foundMatch[2]} rows`;

  const suggestMatch = out.match(/^Gợi ý \((\d+)\)$/);
  if (suggestMatch) return `Suggestions (${suggestMatch[1]})`;

  const updatedMatch = out.match(/^Cập nhật (.+)$/);
  if (updatedMatch) return `Updated ${updatedMatch[1]}`;

  const datasetMatch = out.match(/^Dữ liệu chuẩn (\d+) ngày$/);
  if (datasetMatch) return `Standard ${datasetMatch[1]}-day dataset`;

  const noMatch = out.match(/^Không tìm thấy dữ liệu khớp với “(.+)”\.$/);
  if (noMatch) return `No data matching "${noMatch[1]}".`;

  if (out.startsWith("Xếp hạng Top cao nhất")) {
    return out
      .replace("Xếp hạng Top cao nhất", "Top Performing SKUs")
      .replace("sản phẩm", "items");
  }
  if (out.startsWith("Xếp hạng Nhóm thấp nhất")) {
    return out
      .replace("Xếp hạng Nhóm thấp nhất", "Lowest Performing SKUs")
      .replace("sản phẩm", "items");
  }

  return text;
}

export function useSiaTranslator() {
  const locale = useLocale();
  const tr = useCallback(
    (text: string) => translateSiaText(text, locale),
    [locale],
  );
  return { locale, isEn: locale === "en", tr };
}
