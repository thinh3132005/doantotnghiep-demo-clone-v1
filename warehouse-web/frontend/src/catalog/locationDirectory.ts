import type { CatalogLoader, CatalogPage } from './lookup'

export type Kind = 'locations' | 'stores'
export type Point = { id: number; code: string; name: string; is_active: boolean }
export type StoreProfile = { name: string; address: string; contact_name: string; contact_phone: string }
export type Item = Point & { has_profile?: boolean; store_name?: string; address?: string; is_central?: boolean; store_code?: string | null; location?: Point }
export type History = { id: number; actor: string; at: string; reason: string; before: Record<string, unknown>; after: Record<string, unknown> }
export type Detail = Item & {
  profile?: StoreProfile | null
  point_address?: string
  mapping_locked?: boolean
  contact_name?: string
  contact_phone?: string
  area_sqm?: string | null
  actions: string[]
  revision: string
  history: History[]
  history_page: number
  history_pages: number
}
export type Listing = CatalogPage<Item> & { count: number; actions: string[]; summary?: { total: number; active: number } }
export const base = '/api/inventory/location-catalog/'

export async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { credentials: 'same-origin', ...init })
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(body.detail || `Yêu cầu thất bại (${response.status}).`)
  }
  return response.json() as Promise<T>
}

function loader(kind: Kind, context = ''): CatalogLoader<Item> {
  return (q, page, signal) => request(`${base}${kind}/?${new URLSearchParams({ q, page: String(page), context })}`, { signal })
}

const loadStores = loader('stores')
const stores: CatalogLoader<Item> = async (query, page, signal) => {
  const data = await loadStores(query, page, signal)
  const label = (store: Item) => ({ ...store, name: store.store_name || 'Chưa có hồ sơ' })
  return { ...data, results: data.results.map(label), exact: data.exact ? label(data.exact) : data.exact }
}
export const directoryLookup = { locations: loader('locations'), stores }
export const lookupStockLocation = loader('locations', 'stock')
export const mappingLookup = loader('locations', 'mapping')
export const lookupReplenishmentStore = loader('stores', 'replenishment')
export const lookupTransferDestination = loader('locations', 'transfer')
