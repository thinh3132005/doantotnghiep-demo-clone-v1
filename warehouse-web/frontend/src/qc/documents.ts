const labels = new Map([
  ['DELIVERY_NOTE', 'Phiếu giao hàng'],
  ['INVOICE', 'Hóa đơn'],
  ['CO', 'Giấy chứng nhận xuất xứ (CO)'],
  ['CQ', 'Giấy chứng nhận chất lượng (CQ)'],
])

export function documentLabel(code: string) {
  return labels.get(code) ?? 'Chứng từ ' + code
}

export function validDocument(code: string) {
  return /^[A-Z0-9_]{1,23}$/.test(code)
}

export function requiredDocuments(codes: string[]) {
  return [...new Set(['DELIVERY_NOTE', ...codes])]
}

export function documentChoices(previous: string[], selected: string[]) {
  return [...new Set([...labels.keys(), ...previous.filter(validDocument), ...selected])]
}

export function documentList(codes: string[]) {
  return requiredDocuments(codes).map(documentLabel).join(', ')
}
