import { useLayoutEffect, useRef, useState } from 'react';
import { MessageSquareText, ThumbsDown, ThumbsUp } from 'lucide-react';
import { chatApi, ChatError } from './api';
import type { FeedbackBody, WidgetProps } from './types';

type Props = Pick<WidgetProps, 'transport'> & { messageId: string };

export function Feedback({ messageId, transport }: Props) {
  const pending = useRef<AbortController | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const [open, setOpen] = useState(false);
  const [rating, setRating] = useState<FeedbackBody['rating']>();
  const [review, setReview] = useState(false);
  const [train, setTrain] = useState(false);
  const [correction, setCorrection] = useState('');
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState('');
  const [error, setError] = useState('');

  useLayoutEffect(() => () => pending.current?.abort(), []);
  useLayoutEffect(() => {
    if (open) form.current?.scrollIntoView?.({ block: 'nearest' });
  }, [open, review, error]);

  async function submit() {
    if (!rating || pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError('');
    try {
      const receipt = await chatApi(transport, controller.signal).feedback({
        message_id: messageId,
        rating,
        consent_to_review: review,
        consent_to_train: review && train,
        ...(review && correction.trim() && { correction: correction.trim() }),
      });
      if (controller.signal.aborted) return;
      setSaved(
        receipt.status === 'PENDING_REVIEW'
          ? 'Đã gửi chờ duyệt'
          : 'Đã ghi nhận',
      );
      setOpen(false);
    } catch (err) {
      if (controller.signal.aborted) return;
      const status = err instanceof ChatError ? err.status : 0;
      setError(
        status === 401 || status === 403
          ? 'Hãy đăng nhập lại để gửi góp ý.'
          : status === 404
            ? 'Không tìm thấy tin nhắn này.'
            : 'Chưa gửi được góp ý. Vui lòng thử lại.',
      );
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <div className="hqh-feedback">
      <button
        type="button"
        aria-expanded={open}
        disabled={busy}
        onClick={() => setOpen(!open)}
      >
        <MessageSquareText size={14} aria-hidden="true" />
        {open ? 'Đóng góp ý' : saved ? 'Sửa góp ý' : 'Góp ý'}
      </button>
      {saved && !open && <small role="status">{saved}</small>}
      {open && (
        <form
          ref={form}
          aria-label="Góp ý câu trả lời"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <fieldset disabled={busy}>
            <legend>Câu trả lời này có hữu ích không?</legend>
            <div className="hqh-feedback-rating">
              <button
                type="button"
                aria-pressed={rating === 'HELPFUL'}
                onClick={() => setRating('HELPFUL')}
              >
                <ThumbsUp size={15} aria-hidden="true" /> Hữu ích
              </button>
              <button
                type="button"
                aria-pressed={rating === 'NOT_HELPFUL'}
                onClick={() => setRating('NOT_HELPFUL')}
              >
                <ThumbsDown size={15} aria-hidden="true" /> Chưa hữu ích
              </button>
            </div>
            <label>
              <input
                type="checkbox"
                checked={review}
                onChange={(e) => {
                  setReview(e.target.checked);
                  if (!e.target.checked) {
                    setTrain(false);
                    setCorrection('');
                  }
                }}
              />
              Cho phép nhóm xem xét tin nhắn và góp ý
            </label>
            <label>
              <input
                type="checkbox"
                checked={train}
                disabled={!review}
                onChange={(e) => setTrain(e.target.checked)}
              />
              Cho phép dùng mẫu đã khử định danh để huấn luyện
            </label>
            {review && (
              <label className="hqh-feedback-detail">
                Nội dung cần sửa (không bắt buộc)
                <textarea
                  maxLength={500}
                  rows={3}
                  value={correction}
                  placeholder="Vui lòng bỏ tên, số điện thoại và mã hồ sơ."
                  onChange={(e) => setCorrection(e.target.value)}
                />
                <small>{correction.length}/500</small>
              </label>
            )}
            {error && <p role="alert">{error}</p>}
            <button
              className="hqh-feedback-send"
              type="submit"
              disabled={!rating}
            >
              {busy ? 'Đang gửi…' : saved ? 'Cập nhật góp ý' : 'Gửi góp ý'}
            </button>
          </fieldset>
        </form>
      )}
    </div>
  );
}
