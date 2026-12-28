import { lazy, Suspense, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import AccessPage from './AccessPage'
import WarehouseAccessPage from './WarehouseAccessPage'
import LoginPage from './LoginPage'
import WarehouseHistoryPage from './WarehouseHistoryPage'
import PurchaseOrdersPage from './PurchaseOrdersPage'
import PurchaseReceiptsPage from './PurchaseReceiptsPage'
import QCPage from './QCPage'
import ExpiryAlertsPage from './ExpiryAlertsPage'
import TransfersPage from './TransfersPage'
import StocktakesPage from './StocktakesPage'
import DemandForecastsPage from './DemandForecastsPage'
import StaffSuggestions from './StaffSuggestions'
import ReplenishmentPreviewPage from './ReplenishmentPreviewPage'
import DeliveryReturnsPage from './DeliveryReturnsPage'
import CatalogLookup from './catalog/CatalogLookup'
import { productUnitLabel } from './catalog/lookup'
import { lookupStockProducts, type Product, type Unit } from './catalog/productDirectory'
import { lookupStockLocation, type Item } from './catalog/locationDirectory'

const LocationCatalog = lazy(() => import('./catalog/LocationCatalog'))
const ProductCatalog = lazy(() => import('./catalog/ProductCatalog'))
const SupplierManagement = lazy(() => import('./SupplierManagement'))

const catalogPages = [
  { page: 'catalogUnits', path: '/warehouse/catalog/units', label: 'Đơn vị tính' },
  { page: 'catalogProducts', path: '/warehouse/catalog/products', label: 'Sản phẩm' },
  { page: 'catalogSuppliers', path: '/warehouse/catalog/suppliers', label: 'Nhà cung cấp' },
  { page: 'catalogStores', path: '/warehouse/catalog/stores', label: 'Cửa hàng' },
  { page: 'catalogLocations', path: '/warehouse/catalog/locations', label: 'Kho và điểm tồn' },
] as const
type CatalogPage = (typeof catalogPages)[number]['page']

type Area = 'admin' | 'warehouse' | 'sales'
type Session = { suggestion_kinds?: string[]; authenticated: boolean; username: string | null; csrf_token: string; profiles: string[]; warehouse_roles?: string[]; warehouse_catalog_access?: boolean; warehouse_access_admin?: boolean; areas: Area[]; purchase_actions: string[]; qc_actions: string[]; location_catalog_actions?: string[]; stock_access: boolean; receiving_access: boolean; receipt_access: boolean; transfer_access: boolean; stocktake_access: boolean; delivery_return_access: boolean }
type StockRow = {
  lot_id: number
  supplier_lot_code: string
  expires_on: string | null
  physical: string
  reserved: string
  quarantined: string
  available: string
}
type StockSnapshot = {
  location_code: string
  sku: string
  physical: string
  reserved: string
  quarantined: string
  available: string
  incoming: string
  transfer_incoming: string
  lots: StockRow[]
}
type Page = CatalogPage | 'overview' | 'access' | 'history' | 'stock' | 'ledger' | 'purchase' | 'receiving' | 'qc' | 'expiry' | 'transfers' | 'stocktakes' | 'deliveryReturns' | 'forecasts' | 'replenishment' | 'sales'
type IconName = 'grid' | 'warehouse' | 'sales' | 'users' | 'history' | 'search' | 'logout' | 'arrow' | 'shield' | 'box'

const iconPaths: Record<IconName, ReactNode> = {
  grid: <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
  warehouse: <><path d="M3 9.5 12 4l9 5.5V20H3z" /><path d="M7 20v-8h10v8M7 15h10" /></>,
  sales: <><path d="M4 7h16v13H4zM8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M4 12h16M10 12v2h4v-2" /></>,
  users: <><circle cx="9" cy="8" r="3" /><path d="M3.5 20v-2a5.5 5.5 0 0 1 11 0v2zM16 5a3 3 0 0 1 0 6M17 14a4 4 0 0 1 3.5 4v2" /></>,
  history: <><path d="M3 12a9 9 0 1 0 3-6.7M3 4v5h5" /><path d="M12 7v5l3 2" /></>,
  search: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 5 5" /></>,
  logout: <><path d="M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5M15 7l5 5-5 5M8 12h12" /></>,
  arrow: <><path d="M4 12h16M14 6l6 6-6 6" /></>,
  shield: <><path d="M12 2 4 5v6c0 5 3.5 8.5 8 11 4.5-2.5 8-6 8-11V5z" /><path d="m9 12 2 2 4-4" /></>,
  box: <><path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10" /></>,
}

function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return <svg aria-hidden="true" focusable="false" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{iconPaths[name]}</svg>
}

function currentPage(pathname: string): Page {
  if (pathname.startsWith('/warehouse/catalog')) {
    const path = pathname.replace(/\/$/, '')
    return catalogPages.find(item => path === item.path)?.page ?? 'catalogLocations'
  }
  if (pathname.startsWith('/warehouse/replenishment')) return 'replenishment'
  if (pathname.startsWith('/warehouse/demand-forecasts')) return 'forecasts'
  if (pathname.startsWith('/warehouse/delivery-returns')) return 'deliveryReturns'
  if (pathname.startsWith('/warehouse/stocktakes')) return 'stocktakes'
  if (pathname.startsWith('/warehouse/transfers')) return 'transfers'
  if (pathname.startsWith('/warehouse/expiry-alerts')) return 'expiry'
  if (pathname.startsWith('/warehouse/qc')) return 'qc'
  if (pathname.startsWith('/warehouse/purchase-orders')) return 'purchase'
  if (pathname.startsWith('/warehouse/receipts')) return 'receiving'
  if (pathname.startsWith('/warehouse/history')) return 'ledger'
  if (pathname.startsWith('/warehouse')) return 'stock'
  if (pathname.startsWith('/sales')) return 'sales'
  if (pathname.startsWith('/admin/access')) return 'access'
  if (pathname.startsWith('/admin/history')) return 'history'
  return 'overview'
}

function areaForPage(page: Page): Area {
  return catalogPages.some(item => item.page === page) || page === 'stock' || page === 'ledger' || page === 'purchase' || page === 'receiving' || page === 'qc' || page === 'expiry' || page === 'transfers' || page === 'stocktakes' || page === 'deliveryReturns' || page === 'forecasts' || page === 'replenishment' ? 'warehouse' : page === 'sales' ? 'sales' : 'admin'
}

function canOpenPage(session: Session, page: Page): boolean {
  if ((page === 'catalogLocations' || page === 'catalogStores') && !(session.warehouse_catalog_access ?? session.stock_access) && !session.location_catalog_actions?.length) return false
  if ((page === 'catalogProducts' || page === 'catalogUnits') && !(session.warehouse_catalog_access ?? session.stock_access)) return false
  if (page === 'catalogSuppliers' && !session.purchase_actions.some(action => [
    'inventory.purchase.create', 'inventory.purchase.approve', 'inventory.purchase-price.create', 'inventory.purchase-price.approve',
  ].includes(action))) return false
  if (page === 'deliveryReturns' && !session.delivery_return_access) return false
  if (page === 'stocktakes' && !session.stocktake_access) return false
  if (page === 'transfers' && !session.transfer_access) return false
  if (page === 'history') return false // Read-audit API is not available yet.
  if (page === 'expiry' && !session.stock_access && !session.qc_actions?.includes('inventory.qc.configure')) return false
  if (page === 'purchase' && !session.purchase_actions?.length) return false
  if (page === 'receiving' && !session.receipt_access) return false
  if (page === 'qc' && !session.qc_actions?.length) return false
  if ((page === 'stock' || page === 'ledger' || page === 'forecasts' || page === 'replenishment') && !session.stock_access) return false
  if (page === 'access' && !canManageWarehouseAccess(session)) return false
  return session.areas.includes(areaForPage(page))
}

function canManageWarehouseAccess(session: Session) {
  return session.warehouse_access_admin || session.profiles.includes('ADMINISTRATION')
}

function firstAvailablePath(session: Session): string | null {
  if (session.areas.includes('admin')) return '/admin'
  if (session.stock_access) return '/warehouse'
  if (session.receipt_access) return '/warehouse/receipts'
  if (session.qc_actions?.length) return '/warehouse/qc'
  if (session.transfer_access) return '/warehouse/transfers'
  if (session.stocktake_access) return '/warehouse/stocktakes'
  if (session.location_catalog_actions?.length || session.warehouse_catalog_access) return '/warehouse/catalog/locations'
  if (session.delivery_return_access) return '/warehouse/delivery-returns'
  if (session.purchase_actions?.length) return '/warehouse/purchase-orders'
  if (session.areas.includes('sales')) return '/sales'
  return null
}

function formatExpiry(value: string | null): string {
  if (!value) return 'Chưa ghi nhận'
  const [year, month, day] = value.split('-')
  return `${day}/${month}/${year}`
}

async function readError(response: Response): Promise<string> {
  try {
    const payload = await response.json() as { detail?: string }
    return payload.detail || `Yêu cầu thất bại (${response.status}).`
  } catch {
    return `Yêu cầu thất bại (${response.status}).`
  }
}

function NavLink({ href, icon, children, active }: { href: string; icon: IconName; children: ReactNode; active: boolean }) {
  return <a className={`side-link${active ? ' is-active' : ''}`} href={href} aria-current={active ? 'page' : undefined}><Icon name={icon} />{children}</a>
}

function Brand() {
  return <div className="brand"><span className="brand-mark" aria-hidden="true"><span /><span /><span /><span /></span><span><strong>Hệ thống bán lẻ</strong><small>Không gian nội bộ</small></span></div>
}

function Sidebar({ page, session }: { page: Page; session: Session }) {
  const area = areaForPage(page)
  const [menuOpen, setMenuOpen] = useState(false)
  const isWarehouse = area === 'warehouse' || page === 'access'
  const canManageAccess = canManageWarehouseAccess(session)
  const catalogEntry = catalogPages.find(item => item.page === 'catalogLocations' && canOpenPage(session, item.page))
    ?? catalogPages.find(item => canOpenPage(session, item.page))
  const navigation = <>
    <div className="side-section">
      <p className="side-caption">KHU VỰC LÀM VIỆC</p>
      <div className="workspace-links">
        {session.areas.includes('admin') && <a href="/admin" className={area === 'admin' ? 'is-selected' : ''}><Icon name="grid" size={18} />Admin</a>}
        {session.areas.includes('warehouse') && <a href={session.stock_access ? '/warehouse' : session.receipt_access ? '/warehouse/receipts' : session.qc_actions?.length ? '/warehouse/qc' : session.transfer_access ? '/warehouse/transfers' : session.stocktake_access ? '/warehouse/stocktakes' : session.delivery_return_access ? '/warehouse/delivery-returns' : (session.location_catalog_actions?.length || session.warehouse_catalog_access) ? '/warehouse/catalog/locations' : '/warehouse/purchase-orders'} className={area === 'warehouse' ? 'is-selected' : ''}><Icon name="warehouse" size={18} />Kho</a>}
        {session.areas.includes('sales') && <a href="/sales" className={area === 'sales' ? 'is-selected' : ''}><Icon name="sales" size={18} />Bán hàng</a>}
      </div>
    </div>
    <nav className="side-section side-navigation" aria-label="Trang trong khu vực">
      <p className="side-caption">ĐIỀU HƯỚNG</p>
      {area === 'admin' && <>
        <NavLink href="/admin" icon="grid" active={page === 'overview'}>Tổng quan</NavLink>
        {canManageAccess && <NavLink href="/admin/access" icon="users" active={page === 'access'}>Tài khoản & quyền</NavLink>}
      </>}
      {area === 'warehouse' && <>
        <div className="warehouse-nav-group">
          {session.stock_access && <>
            <NavLink href="/warehouse" icon="box" active={page === 'stock'}>Xem tồn kho</NavLink>
            <NavLink href="/warehouse/history" icon="history" active={page === 'ledger'}>Lịch sử giao dịch</NavLink>
          </>}
          {(session.stock_access || session.qc_actions?.includes('inventory.qc.configure')) && <NavLink href="/warehouse/expiry-alerts" icon="history" active={page === 'expiry'}>Cảnh báo hạn dùng</NavLink>}
          {session.stocktake_access && <NavLink href="/warehouse/stocktakes" icon="warehouse" active={page === 'stocktakes'}>Kiểm kê</NavLink>}
          {session.transfer_access && <NavLink href="/warehouse/transfers" icon="warehouse" active={page === 'transfers'}>Điều chuyển</NavLink>}
        </div>
        <div className="warehouse-nav-group">
          {session.purchase_actions?.length > 0 && <NavLink href="/warehouse/purchase-orders" icon="box" active={page === 'purchase'}>Đơn mua hàng</NavLink>}
          {session.receipt_access && <NavLink href="/warehouse/receipts" icon="warehouse" active={page === 'receiving'}>Nhận hàng</NavLink>}
          {session.qc_actions?.length > 0 && <NavLink href="/warehouse/qc" icon="shield" active={page === 'qc'}>Kiểm tra chất lượng</NavLink>}
          {session.delivery_return_access && <NavLink href="/warehouse/delivery-returns" icon="box" active={page === 'deliveryReturns'}>Hàng trả tại quầy</NavLink>}
        </div>
        <div className="warehouse-nav-group">
          {session.stock_access && <>
            <NavLink href="/warehouse/replenishment" icon="box" active={page === 'replenishment'}>Xem trước thiếu hụt</NavLink>
            <NavLink href="/warehouse/demand-forecasts" icon="history" active={page === 'forecasts'}>Dự báo nhu cầu</NavLink>
          </>}
          {catalogEntry && <NavLink href={catalogEntry.path} icon="grid" active={catalogPages.some(item => item.page === page)}>Danh mục</NavLink>}
        </div>
      </>}
      {area === 'sales' && <NavLink href="/sales" icon="sales" active={page === 'sales'}>Không gian Bán hàng</NavLink>}
    </nav>
  </>
  return <aside className="sidebar">
    {isWarehouse ? <div className="warehouse-rail-heading">
      <div className="warehouse-brand"><Icon name="warehouse" size={23} /><strong>Web Kho</strong></div>
      <button className="warehouse-menu-toggle" type="button" onClick={() => setMenuOpen(open => !open)}
        aria-expanded={menuOpen} aria-controls="warehouse-navigation">
        {menuOpen ? 'Đóng menu' : 'Menu'}
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d={menuOpen ? 'm6 6 12 12M18 6 6 18' : 'M4 6h16M4 12h16M4 18h16'} /></svg>
      </button>
    </div> : <Brand />}
    {isWarehouse
      ? <div className="sidebar-content" id="warehouse-navigation" data-menu-open={menuOpen}>{navigation}</div>
      : navigation}
    {!isWarehouse && <div className="side-footer"><span className="side-footer-dot" />Khung giao diện MVP</div>}
  </aside>
}

const pageLabels: Record<Page, { area: string; name: string }> = {
  overview: { area: 'Admin Panel', name: 'Tổng quan' },
  access: { area: 'Admin Panel', name: 'Tài khoản & quyền' },
  history: { area: 'Admin Panel', name: 'Lịch sử sự kiện' },
  stock: { area: 'Kho', name: 'Xem tồn kho' },
  ledger: { area: 'Kho', name: 'Lịch sử giao dịch' },
  purchase: { area: 'Kho', name: 'Mua hàng cấp chuỗi' },
  receiving: { area: 'Kho', name: 'Nhận hàng' },
  qc: { area: 'Kho', name: 'Kiểm tra chất lượng' },
  expiry: { area: 'Kho', name: 'Cảnh báo hạn dùng' },
  transfers: { area: 'Kho', name: 'Điều chuyển' },
  replenishment: { area: 'Kho', name: 'Xem trước thiếu hụt' },
  forecasts: { area: 'Kho', name: 'Dự báo nhu cầu' },
  deliveryReturns: { area: 'Kho', name: 'Hàng trả tại quầy' },
  stocktakes: { area: 'Kho', name: 'Kiểm kê' },
  catalogLocations: { area: 'Danh mục Kho', name: 'Kho và điểm tồn' },
  catalogStores: { area: 'Danh mục Kho', name: 'Cửa hàng' },
  catalogSuppliers: { area: 'Danh mục Kho', name: 'Nhà cung cấp' },
  catalogUnits: { area: 'Danh mục Kho', name: 'Đơn vị tính' },
  catalogProducts: { area: 'Danh mục Kho', name: 'Sản phẩm' },
  sales: { area: 'Bán hàng', name: 'Không gian Bán hàng' },
}

function WorkspaceLayout({ page, session, onSignOut, signingOut }: { page: Page; session: Session; onSignOut: () => void; signingOut: boolean }) {
  const label = pageLabels[page]
  const canManageAccess = canManageWarehouseAccess(session)
  const isCatalog = catalogPages.some(item => item.page === page)
  const isWarehouse = areaForPage(page) === 'warehouse' || page === 'access'
  return <div className={isWarehouse ? 'app-layout warehouse-ui' : 'app-layout'}>
    {isWarehouse && <a className="warehouse-skip" href="#warehouse-content">Đến nội dung chính</a>}
    <Sidebar page={page} session={session} />
    <div className="app-main">
      <header className="topbar">
        <div className="breadcrumb"><span>{label.area}</span><span className="breadcrumb-divider">/</span><strong>{label.name}</strong></div>
        <div className="user-tools"><span className="user-avatar" aria-hidden="true">{session.username?.slice(0, 1).toUpperCase() || 'N'}</span><span className="user-name">{session.username}</span><button className="icon-button" type="button" title="Đăng xuất" aria-label="Đăng xuất" onClick={onSignOut} disabled={signingOut}><Icon name="logout" /></button></div>
      </header>
      <main className="page-content" id={isWarehouse ? 'warehouse-content' : undefined} tabIndex={isWarehouse ? -1 : undefined}>
        {page === 'overview' && <OverviewPage username={session.username} areas={session.areas} />}
        {page === 'access' && (canManageAccess ? (session.warehouse_access_admin ? <WarehouseAccessPage csrfToken={session.csrf_token} /> : <AccessPage csrfToken={session.csrf_token} />) : <p className="alert-message" role="alert">Chỉ Quản trị viên được quản lý truy cập.</p>)}
        {page === 'history' && <ComingPage area="Admin Panel" title="Lịch sử sự kiện" description="Nhật ký kiểm toán quan trọng sẽ được hiển thị theo quyền và phạm vi được giao khi API đọc lịch sử sẵn sàng." icon="history" />}
        {page === 'stock' && <StockPage />}
        {isCatalog && <>
          <header className="catalog-workspace-heading">
            <h1>Danh mục quản lý kho</h1>
            <nav className="catalog-tabs" aria-label="Danh mục Kho">
              {catalogPages.filter(item => canOpenPage(session, item.page)).map(item =>
                <a key={item.page} href={item.path} aria-current={item.page === page ? 'page' : undefined}>{item.label}</a>)}
            </nav>
          </header>
          <Suspense fallback={<p role="status">Đang mở danh mục…</p>}>
            {(page === 'catalogLocations' || page === 'catalogStores') &&
              <LocationCatalog key={page} csrfToken={session.csrf_token} kind={page === 'catalogLocations' ? 'locations' : 'stores'} />}
            {page === 'catalogProducts' && <ProductDirectoryPage kind="products" />}
            {page === 'catalogUnits' && <ProductDirectoryPage kind="units" />}
            {page === 'catalogSuppliers' && <SupplierManagement csrfToken={session.csrf_token} />}
          </Suspense>
        </>}
        {page === 'ledger' && <WarehouseHistoryPage />}
        {page === 'purchase' && <PurchaseOrdersPage csrfToken={session.csrf_token} username={session.username || ''} />}
        {page === 'receiving' && <PurchaseReceiptsPage csrfToken={session.csrf_token} />}
        {page === 'qc' && <QCPage csrfToken={session.csrf_token} />}
        {page === 'replenishment' && <>
          <StaffSuggestions csrfToken={session.csrf_token} kinds={session.suggestion_kinds ?? []} />
          <ReplenishmentPreviewPage csrfToken={session.csrf_token} staff={!!session.suggestion_kinds?.length} />
        </>}
        {page === 'forecasts' && <DemandForecastsPage />}
        {page === 'deliveryReturns' && <DeliveryReturnsPage csrfToken={session.csrf_token} />}
        {page === 'stocktakes' && <StocktakesPage csrfToken={session.csrf_token} username={session.username || ''} />}
        {page === 'transfers' && <TransfersPage csrfToken={session.csrf_token} username={session.username || ''} />}
        {page === 'expiry' && <ExpiryAlertsPage csrfToken={session.csrf_token} />}
        {page === 'sales' && <ComingPage area="Bán hàng" title="Không gian Bán hàng" description="Các màn xử lý đơn, voucher và phê duyệt sẽ được bổ sung cùng từng nghiệp vụ BE/API của phân hệ Bán hàng." icon="sales" />}
      </main>
    </div>
  </div>
}

function PageHeading({ eyebrow, title, description, aside }: { eyebrow: string; title: string; description: string; aside?: ReactNode }) {
  return <div className="content-heading"><div><p className="page-eyebrow">{eyebrow}</p><h1>{title}</h1><p className="page-description">{description}</p></div>{aside}</div>
}

function OverviewPage({ username, areas }: { username: string | null; areas: Area[] }) {
  return <>
    <PageHeading eyebrow="ADMIN PANEL" title="Tổng quan hệ thống" description="Theo dõi hoạt động Bán hàng, Kho và các sự kiện quan trọng trong phạm vi được phân quyền." aside={<span className="soft-badge"><Icon name="shield" size={16} />Chỉ đọc số liệu</span>} />
    <section className="welcome-panel" aria-label="Giới thiệu trang tổng quan">
      <div className="welcome-copy"><span className="welcome-tag">KHÔNG GIAN THEO DÕI</span><h2>Chào {username || 'bạn'},<br />mọi khu vực ở một nơi.</h2><p>Khung tổng quan đã sẵn sàng. Số liệu sẽ xuất hiện khi các API tổng hợp được triển khai; không hiển thị dữ liệu mẫu như số liệu thật.</p></div>
      <div className="welcome-art" aria-hidden="true"><span className="art-ring" /><span className="art-card art-card-one" /><span className="art-card art-card-two" /><span className="art-dot" /></div>
    </section>
    <div className="overview-bottom">
      <section className="surface-panel"><div className="panel-title"><div><p className="section-kicker">THEO DÕI</p><h2>Sự kiện quan trọng</h2></div><Icon name="history" size={22} /></div><div className="empty-feed"><span className="empty-feed-icon"><Icon name="history" size={25} /></span><h3>Chưa có dữ liệu lịch sử</h3><p>Nhật ký sẽ được hiển thị tại đây sau khi có API đọc audit theo quyền.</p></div></section>
      <section className="surface-panel next-panel"><div className="panel-title"><div><p className="section-kicker">LUỒNG LÀM VIỆC</p><h2>Đi tới nghiệp vụ</h2></div></div><p className="panel-intro">Mở khu vực theo nhiệm vụ của bạn. Quyền truy cập dữ liệu vẫn được backend kiểm tra.</p>{areas.includes('warehouse') && <a className="quick-link" href="/warehouse"><span className="quick-icon"><Icon name="warehouse" /></span><span><strong>Kho</strong><small>Xem tồn theo điểm và SKU</small></span><Icon name="arrow" size={18} /></a>}{areas.includes('sales') && <a className="quick-link" href="/sales"><span className="quick-icon quick-icon-blue"><Icon name="sales" /></span><span><strong>Bán hàng</strong><small>Khung nghiệp vụ đang xây dựng</small></span><Icon name="arrow" size={18} /></a>}{!areas.includes('warehouse') && !areas.includes('sales') && <p className="panel-intro">Chưa có khu nghiệp vụ khác được cấp quyền cho tài khoản này.</p>}</section>
    </div>
  </>
}

function ComingPage({ area, title, description, icon }: { area: string; title: string; description: string; icon: IconName }) {
  return <><PageHeading eyebrow={area.toUpperCase()} title={title} description={description} /><section className="coming-panel"><span className="coming-icon"><Icon name={icon} size={36} /></span><span className="welcome-tag coming-tag">KHUNG GIAO DIỆN</span><h2>Khu vực đã có vị trí riêng</h2><p>Chức năng sẽ được nối với BE/API theo từng đầu việc nhỏ để nhóm kiểm tra và review ngay khi hoàn thành.</p></section></>
}

function StockPage() {
  const [point, setPoint] = useState<Item | null>(null)
  const location = point?.code ?? ''
  const [product, setProduct] = useState<Product | null>(null)
  const [unresolvedSku, setUnresolvedSku] = useState(false)
  const [stock, setStock] = useState<StockSnapshot | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  async function loadStock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!point || !product || unresolvedSku) return
    setBusy(true)
    setMessage('')
    setStock(null)
    try {
      const query = new URLSearchParams({ location: location.trim(), sku: product.sku })
      const response = await fetch(`/api/inventory/stock/?${query}`, { credentials: 'same-origin' })
      if (!response.ok) throw new Error(await readError(response))
      setStock(await response.json() as StockSnapshot)
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Không đọc được tồn kho.')
    } finally {
      setBusy(false)
    }
  }

  return <>
    <PageHeading eyebrow="VẬN HÀNH KHO" title="Xem tồn kho" description="Tra cứu số dư và lượng đang về theo SKU, điểm tồn được phân công. Số lượng hiển thị theo đơn vị cơ sở của SKU." />
    <section className="surface-panel filter-panel" aria-label="Tra cứu tồn kho"><div className="panel-title"><div><p className="section-kicker">BỘ LỌC</p><h2>Tra cứu tồn theo điểm</h2></div><span className="filter-icon"><Icon name="search" /></span></div><form className="stock-form" onSubmit={loadStock} aria-busy={busy}><CatalogLookup label="Mã điểm tồn" load={lookupStockLocation} value={point} disabled={busy} onChange={item => {
      if (item?.id !== point?.id) { setProduct(null); setUnresolvedSku(false); setStock(null); setMessage('') }
      setPoint(item)
    }} />
      <CatalogLookup key={location.trim()} label="SKU" load={lookupStockProducts(location.trim())}
        value={product} onChange={item => { setProduct(item); setStock(null); setMessage('') }}
        onPendingChange={setUnresolvedSku} disabled={busy || !location.trim()} details={productUnitLabel} />
      <button className="primary-button" type="submit" disabled={busy || !point || !product || unresolvedSku}><Icon name="search" size={17} />{busy ? 'Đang tra cứu…' : 'Xem tồn kho'}</button></form></section>
    {message && <p className="alert-message" role="alert">{message}</p>}
    {stock ? <section className="stock-result" aria-label="Kết quả tồn kho"><div className="result-heading"><div><p className="section-kicker">KẾT QUẢ TRA CỨU</p><h2>{stock.sku} <span>tại {stock.location_code}</span></h2></div></div><div className="stock-summary"><div><span>Thực tế</span><strong>{stock.physical}</strong></div><div><span>Đã giữ</span><strong>{stock.reserved}</strong></div><div><span>Cách ly</span><strong>{stock.quarantined}</strong></div><div className="available"><span>Khả dụng</span><strong>{stock.available}</strong></div><div className="incoming"><span>PO đang về</span><strong>{stock.incoming}</strong></div><div className="incoming"><span>Điều chuyển đang vận chuyển đến</span><strong>{stock.transfer_incoming || '0'}</strong></div></div><p className="stock-incoming-note">Đang về là phần PO đã duyệt chưa thực nhận tại kho trung tâm; chưa nằm trong tồn thực tế hoặc khả dụng.</p><div className="surface-panel lot-panel"><div className="panel-title"><div><p className="section-kicker">CHI TIẾT</p><h2>Tồn theo lô</h2></div><span className="lot-count">{stock.lots.length} lô</span></div>{stock.lots.length === 0 ? <p className="lot-empty">Chưa có số dư tại điểm này.</p> : <div className="table-wrap"><table><thead><tr><th>Lô nội bộ</th><th>Mã lô nhà cung cấp</th><th>Hạn sử dụng</th><th>Thực tế</th><th>Đã giữ</th><th>Cách ly</th><th>Khả dụng</th></tr></thead><tbody>{stock.lots.map(row => <tr key={row.lot_id}><td><strong>#{row.lot_id}</strong></td><td>{row.supplier_lot_code || 'Chưa ghi nhận'}</td><td>{formatExpiry(row.expires_on)}</td><td>{row.physical}</td><td>{row.reserved}</td><td>{row.quarantined}</td><td className="available-cell">{row.available}</td></tr>)}</tbody></table></div>}</div></section> : <section className="stock-empty"><span className="stock-empty-icon"><Icon name="box" size={32} /></span><h2>Tra cứu tồn kho</h2><p>Chọn điểm tồn và SKU ở phía trên để xem số dư và các lô liên quan.</p></section>}
  </>
}

function NoAreaPage({ username, onSignOut, signingOut }: { username: string | null; onSignOut: () => void; signingOut: boolean }) {
  return <main className="no-area-page"><div className="no-area-card"><span className="no-area-icon"><Icon name="shield" size={26} /></span><p className="page-eyebrow">ỨNG DỤNG NỘI BỘ</p><h1>Chưa có khu vực làm việc khả dụng</h1><p>Tài khoản {username && <strong>{username}</strong>} đã đăng nhập nhưng chưa có quyền thao tác và phạm vi điểm phù hợp với các màn hình hiện có. Hãy liên hệ Quản trị viên để được phân công.</p><button className="primary-button" type="button" onClick={onSignOut} disabled={signingOut}>{signingOut ? 'Đang đăng xuất…' : 'Đăng xuất'}</button></div></main>
}

export default function InternalApp() {
  const [session, setSession] = useState<Session | null>(null)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/admin/session/', { credentials: 'same-origin', signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error(await readError(response))
        setSession(await response.json() as Session)
      })
      .catch(error => {
        if (error.name !== 'AbortError') setMessage('Không kết nối được máy chủ. Hãy thử tải lại trang.')
      })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!session?.authenticated) return
    const { pathname, hash } = window.location
    const legacyPage = hash === '#danh-muc' && pathname === '/warehouse/purchase-orders' ? 'catalogSuppliers'
      : hash === '#danh-muc' && pathname === '/warehouse/replenishment' ? 'catalogLocations' : null
    if (legacyPage && canOpenPage(session, legacyPage)) {
      const target = catalogPages.find(item => item.page === legacyPage)
      if (target) window.location.replace(target.path)
      return
    }
    const page = currentPage(pathname)
    if (canOpenPage(session, page)) return
    const path = firstAvailablePath(session)
    if (path) window.location.replace(path)
  }, [session])

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!session) return
    setBusy(true)
    setMessage('')
    try {
      const response = await fetch('/api/admin/login/', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': session.csrf_token }, body: JSON.stringify({ username, password }) })
      if (!response.ok) throw new Error(await readError(response))
      setSession(await response.json() as Session)
      setPassword('')
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Không đăng nhập được.')
    } finally {
      setBusy(false)
    }
  }

  async function signOut() {
    if (!session) return
    setBusy(true)
    setMessage('')
    try {
      const response = await fetch('/api/admin/logout/', { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': session.csrf_token } })
      if (!response.ok) throw new Error(await readError(response))
      setSession(await response.json() as Session)
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Không đăng xuất được.')
    } finally {
      setBusy(false)
    }
  }

  if (!session) return <div className="session-loading" role="status"><span className="loading-mark" /><p>{message || 'Đang kiểm tra phiên đăng nhập…'}</p></div>
  const page = currentPage(window.location.pathname)
  if (!session.authenticated) return <LoginPage username={username} password={password} onUsername={setUsername} onPassword={setPassword} onSubmit={signIn} busy={busy} message={message} />
  if (session.areas.length === 0) return <NoAreaPage username={session.username} onSignOut={signOut} signingOut={busy} />
  if (!canOpenPage(session, page)) return <div className="session-loading" role="status"><span className="loading-mark" /><p>Đang mở khu vực được phân quyền…</p></div>
  return <><WorkspaceLayout page={page} session={session} onSignOut={signOut} signingOut={busy} />{message && <div className="global-alert" role="alert">{message}</div>}</>
}

function ProductDirectoryPage({ kind }: { kind: 'products' | 'units' }) {
  const initialUnit: Unit | null = (() => {
    if (kind !== 'products') return null
    const params = new URLSearchParams(window.location.search)
    const code = params.get('unit')
    if (!code) return null
    return {
      id: Number(params.get('unit_id') || 0),
      code,
      name: params.get('unit_name') || code,
    }
  })()

  return <>
    <ProductCatalog
      key={`${kind}:${initialUnit?.code || ''}`}
      kind={kind}
      initialUnit={initialUnit}
      onProducts={unit => {
        const params = new URLSearchParams({ unit: unit.code, unit_id: String(unit.id), unit_name: unit.name })
        window.location.assign(`/warehouse/catalog/products?${params}`)
      }}
    />
  </>
}
