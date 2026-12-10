import type { CatalogLoader, CatalogPage } from './lookup'

export type Kind = 'locations' | 'stores'
export type Point = { id: number; code: string; name: string; is_active: boolean }
export type Item = Point & { address?: string; is_central?: boolean; store_code?: string | null; location?: Point }
export type History = { id: number; actor: string; at: string; reason: string; before: Record<string, unknown>; after: Record<string, unknown> }
export type Detail = Item & { revision: string; history: History[]; history_page: number; history_pages: number }
export type Listing = CatalogPage<Item> & { count: number; actions: string[] }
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

export const directoryLookup = { locations: loader('locations'), stores: loader('stores') }
export const mappingLookup = loader('locations', 'mapping')
export const lookupTransferDestination = loader('locations', 'transfer')
