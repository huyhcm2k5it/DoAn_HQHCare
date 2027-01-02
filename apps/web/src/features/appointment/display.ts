const time = new Intl.DateTimeFormat('vi-VN', {
  dateStyle: 'short',
  timeStyle: 'short',
  timeZone: 'Asia/Ho_Chi_Minh',
});
const clock = new Intl.DateTimeFormat('vi-VN', {
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
  timeZone: 'Asia/Ho_Chi_Minh',
});
export function formatAppointmentTime(value: unknown) {
  const date = new Date(typeof value === 'string' ? value : '');
  return Number.isFinite(date.getTime())
    ? time.format(date)
    : 'Chưa có thông tin';
}
export function formatAppointmentClock(value: unknown) {
  const date = new Date(typeof value === 'string' ? value : '');
  return Number.isFinite(date.getTime()) ? clock.format(date) : '--:--';
}
export type StatusTone = 'success' | 'warning' | 'danger' | 'info' | 'neutral';

export function appointmentTone(state: string): StatusTone {
  switch (state) {
    case 'CONFIRMED':
    case 'CHECKED_IN':
    case 'COMPLETED':
      return 'success';
    case 'PENDING_PAYMENT':
    case 'SETTLEMENT_LOCKED':
      return 'warning';
    case 'IN_SERVICE':
      return 'info';
    case 'CANCELLED':
    case 'EXPIRED':
    case 'NO_SHOW':
      return 'danger';
    default:
      return 'neutral';
  }
}

export function chargeTone(status?: string): StatusTone {
  switch (status) {
    case 'PAID':
      return 'success';
    case 'OPEN':
    case 'PENDING':
    case 'UNPAID':
    case 'PAYMENT_PENDING':
    case 'PENDING_PAYMENT':
    case 'REFUND_PENDING':
    case 'UNKNOWN':
      return 'warning';
    case 'REFUNDED':
      return 'info';
    case 'VOID':
    case 'REJECTED':
    case 'CANCELLED':
    case 'FAILED':
      return 'danger';
    default:
      return 'neutral';
  }
}

export function queueTone(state: string): StatusTone {
  switch (state) {
    case 'CALLED':
    case 'DONE':
    case 'COMPLETED':
      return 'success';
    case 'WAITING':
      return 'warning';
    case 'CLAIMED':
    case 'IN_SERVICE':
    case 'IN_PROGRESS':
      return 'info';
    case 'NO_SHOW':
    case 'CANCELLED':
      return 'danger';
    default:
      return 'neutral';
  }
}
export const appointmentLabels: Record<string, string> = {
  SETTLEMENT_LOCKED: 'Đang xác nhận thanh toán',
  CONFIRMED: 'Đã xác nhận',
  PENDING_PAYMENT: 'Chờ thanh toán',
  CHECKED_IN: 'Đã tiếp nhận',
  IN_SERVICE: 'Đang khám',
  COMPLETED: 'Đã hoàn thành',
  CANCELLED: 'Đã hủy',
  EXPIRED: 'Đã hết hạn',
  NO_SHOW: 'Vắng mặt',
};

export const chargeLabels: Record<string, string> = {
  OPEN: 'Chưa thanh toán',
  VOID: 'Khoản thu đã vô hiệu',
  REJECTED: 'Khoản thu bị từ chối',
  PENDING: 'Chưa xác nhận thanh toán',
  UNPAID: 'Chưa thanh toán',
  PAYMENT_PENDING: 'Đang chờ thanh toán',
  PENDING_PAYMENT: 'Chờ thanh toán',
  PAID: 'Đã thanh toán',
  CANCELLED: 'Đã hủy khoản thu',
  REFUNDED: 'Đã hoàn tiền',
  REFUND_PENDING: 'Đang chờ hoàn tiền',
  FAILED: 'Thanh toán chưa thành công',
  UNKNOWN: 'Đang đối soát thanh toán',
};
export const chargeSyncLabels: Record<string, string> = {
  REJECTED: 'Không tạo được khoản thu',
  PENDING: 'Đang tạo khoản thu',
  CREATED: 'Đã tạo khoản thu',
  FAILED: 'Chưa đồng bộ được khoản thu',
  UNKNOWN: 'Đang kiểm tra đồng bộ',
};

export function shortAppointmentId(id: string) {
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(id) ? '#' + id.slice(0, 8) : id;
}
