import { request } from './locationDirectory'
import type { CatalogLoader, CatalogPage } from './lookup'

export type Unit = { id: number; code: string; name: string }
export type PriceOption = { id: number; version: string; unit_price: string }
export type Product = Unit & { capacity?: { available:string; eligible:string; protected:string|null; maximum:string|null; reasons:string[] }; sku: string; base_unit: Unit; quantity_step: string | null; prices?: PriceOption[] }
export type DirectoryKind = 'products' | 'units'
export type DirectoryPage<T> = CatalogPage<T> & { count: number; can_register?: boolean }

const base = '/api/inventory/product-catalog/'

export function listDirectory<T extends Unit>(kind: DirectoryKind, params: URLSearchParams, signal: AbortSignal) {
  return request<DirectoryPage<T>>(`${base}${kind}/?${params}`, { signal })
}

export function readDirectory<T extends Unit>(kind: DirectoryKind, id: number, signal: AbortSignal) {
  return request<T>(`${base}${kind}/${id}/`, { signal })
}

function lookup<T extends Unit>(kind: DirectoryKind, filters: Record<string, string> = {}): CatalogLoader<T> {
  return (q, page, signal) => listDirectory<T>(kind, new URLSearchParams({ ...filters, q, page: String(page) }), signal)
}

export const lookupProducts = lookup<Product>('products')
export const lookupUnits = lookup<Unit>('units')
export const lookupReplenishmentProducts = (store: string) =>
  lookup<Product>('products', { context: 'replenishment', store })
export const lookupPolicyProducts = lookup<Product>('products', { context: 'qc-policy' })
export const lookupPriceProducts = lookup<Product>('products', { context: 'supplier-price' })
export const lookupTransferProducts = lookup<Product>('products', { context: 'transfer-capacity' })
export const lookupPurchaseProducts = (supplierCode: string) =>
  lookup<Product>('products', { context: 'purchase', supplier_code: supplierCode })
export const lookupHistoryProducts = (location: string) =>
  lookup<Product>('products', { context: 'history', location })

export const lookupStockProducts = (location: string) =>
  lookup<Product>('products', { context: 'stock', location })
