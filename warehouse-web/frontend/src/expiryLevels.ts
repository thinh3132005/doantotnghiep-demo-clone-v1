export const levels = {
  NORMAL: 'Bình thường',
  WARNING: 'Sắp hết hạn',
  URGENT: 'Khẩn',
  TODAY: 'Hết hạn hôm nay',
  EXPIRED: 'Đã hết hạn',
}

export function expiryLabel(level: string) {
  return Object.prototype.hasOwnProperty.call(levels, level)
    ? levels[level as keyof typeof levels]
    : 'Chưa xác định'
}
