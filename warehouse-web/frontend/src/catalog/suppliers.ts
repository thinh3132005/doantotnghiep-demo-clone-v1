import type { CatalogLoader } from './lookup'

export type Supplier = {
  code: string
  name: string
  contact_name: string
  email: string
  phone: string
  address: string
  is_active: boolean
}

export const supplierUrl = '/api/inventory/suppliers/'

export class SupplierRequestError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

export async function supplierRequest<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { credentials: 'same-origin', ...init })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({})) as { detail?: string }
    throw new SupplierRequestError(payload.detail || `Yêu cầu thất bại (${response.status}).`, response.status)
  }
  return response.json() as Promise<T>
}

export const lookupSuppliers: CatalogLoader<Supplier> = (q, page, signal) =>
  supplierRequest(`${supplierUrl}?${new URLSearchParams({ context: 'po', q, page: String(page) })}`, { signal })
