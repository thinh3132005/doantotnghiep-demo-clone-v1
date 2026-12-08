export type CatalogItem = { code: string; name: string }
export type CatalogPage<T> = { results: T[]; page: number; pages: number; exact: T | null }
export type CatalogLoader<T> = (query: string, page: number, signal: AbortSignal) => Promise<CatalogPage<T>>

export function exactMatch<T extends CatalogItem>(query: string, page: CatalogPage<T>) {
  return page.exact?.code.toLowerCase() === query.trim().toLowerCase() ? page.exact : null
}

export function acceptLookup(request: AbortSignal, current: AbortSignal | undefined) {
  return !request.aborted && request === current
}

export function pricesForSupplier<T extends { supplier_code: string }>(prices: T[], code?: string) {
  return prices.filter(price => price.supplier_code === code)
}
