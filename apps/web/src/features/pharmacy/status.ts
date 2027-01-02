import type { HoldState } from './types';

export type PharmacyTone =
  'success' | 'warning' | 'danger' | 'info' | 'neutral';

export const statusLabel: Record<HoldState, string> = {
  NOT_HELD: 'Chưa giữ thuốc',
  HELD: 'Đang giữ thuốc',
  SETTLEMENT_LOCKED: 'Đang xác nhận thanh toán',
  COMMITTED: 'Sẵn sàng cấp phát',
  DISPENSED: 'Đã cấp phát',
  RELEASED: 'Đã nhả thuốc',
  EXPIRED: 'Đã hết hạn giữ',
};

export function statusTone(state: HoldState): PharmacyTone {
  switch (state) {
    case 'COMMITTED':
      return 'success';
    case 'HELD':
    case 'SETTLEMENT_LOCKED':
      return 'warning';
    case 'EXPIRED':
    case 'RELEASED':
      return 'danger';
    case 'DISPENSED':
      return 'info';
    case 'NOT_HELD':
    default:
      return 'neutral';
  }
}

export function stockTone(available: number): PharmacyTone {
  if (available <= 0) return 'danger';
  if (available <= 10) return 'warning';
  return 'success';
}

export function stockLabel(available: number): string {
  if (available <= 0) return 'Hết hàng';
  if (available <= 10) return 'Sắp hết';
  return 'Còn hàng';
}

export function shortCode(id: string): string {
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(id)
    ? '#' + id.slice(0, 8).toUpperCase()
    : id;
}
