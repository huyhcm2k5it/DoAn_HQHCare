import { ChevronRight, MapPin } from 'lucide-react';
import type { Card } from './types';

const time = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});
const day = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh',
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
});
const price = new Intl.NumberFormat('vi-VN', {
  style: 'currency',
  currency: 'VND',
});

export function SlotCard({
  card,
  disabled,
  onChoose,
}: {
  card: Card;
  disabled: boolean;
  onChoose: () => void;
}) {
  const start = new Date(card.start_at);
  const hour = time.format(start);
  return (
    <li className="hqh-chat-slot">
      <button
        type="button"
        disabled={disabled}
        onClick={onChoose}
        aria-label={`Chọn lịch ${hour}, ${day.format(start)}, ${card.doctor_name}, ${price.format(card.price)}`}
      >
        <span className="hqh-chat-time">
          <strong>{hour}</strong>
          <small>{day.format(start)}</small>
        </span>
        <span className="hqh-chat-info">
          <b>{card.doctor_name}</b>
          <span>
            {price.format(card.price)} <small>tham khảo</small>
          </span>
          <small>
            <MapPin size={13} aria-hidden="true" /> {card.facility}
          </small>
        </span>
        <ChevronRight size={18} aria-hidden="true" />
      </button>
      <div className="hqh-chat-detail">
        <details>
          <summary>Vì sao gợi ý?</summary>
          <p>{card.reason}</p>
          <small>Nguồn {card.source}</small>
        </details>
        <small>Chưa giữ chỗ</small>
      </div>
    </li>
  );
}
