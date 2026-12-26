export type CatalogItem = { code: string; name: string }
export type CatalogPage<T> = { results: T[]; page: number; pages: number; exact: T | null }
export type CatalogLoader<T> = (query: string, page: number, signal: AbortSignal) => Promise<CatalogPage<T>>

export function exactMatch<T extends CatalogItem>(query: string, page: CatalogPage<T>) {
  return page.exact?.code.toLowerCase() === query.trim().toLowerCase() ? page.exact : null
}

export function acceptLookup(request: AbortSignal, current: AbortSignal | undefined) {
  return !request.aborted && request === current
}

export function lookupEnterAction(key: string, isComposing: boolean, hasSuggestion: boolean) {
  if (key !== 'Enter' || isComposing) return null
  return hasSuggestion ? 'select' : 'prevent-submit'
}

export function updatePurchaseLine<T extends { id: number }>(lines: T[], id: number, update: (line: T) => Partial<T>) {
  return lines.map(line => line.id === id ? { ...line, ...update(line) } : line)
}

export function productUnitLabel(product: { base_unit: CatalogItem }) {
  return `Đơn vị cơ sở ${product.base_unit.code} · ${product.base_unit.name}`
}

export function selectPurchaseProduct<T extends { id: number; prices?: { id: number }[] }>(
  product: T | null, previousProduct: T | null, previousProposal: string,
) {
  const prices = product?.prices ?? []
  return {
    product,
    priceId: prices.length === 1 ? String(prices[0].id) : '',
    proposalId: product && product.id === previousProduct?.id ? previousProposal : '',
  }
}
// The catalog list endpoints return up to 20 records per page.
export function catalogRowNumber(page: number, index: number) {
  return (page - 1) * 20 + index + 1
}
