import { useLayoutEffect, useRef, useState } from 'react';
import { chatApi, ChatError } from './api';
import type { Card, Session, Turn, WidgetProps } from './types';

type Line =
  | { from: 'user'; text: string }
  | { from: 'assistant'; text: string; id: string; lookup?: string };
type Failure = { message: string; retry?: Turn };

function sameOffer(a: Card, b: Card) {
  return (
    a.suggestion_id === b.suggestion_id &&
    a.slot_id === b.slot_id &&
    a.department_id === b.department_id &&
    a.doctor_id === b.doctor_id &&
    a.service_id === b.service_id &&
    a.facility === b.facility &&
    a.doctor_name === b.doctor_name &&
    a.price === b.price &&
    Date.parse(a.start_at) === Date.parse(b.start_at)
  );
}

export function useChat({
  transport,
  onHandoff,
  isFaqUnavailable,
}: WidgetProps) {
  const session = useRef<Session | null>(null);
  const confirmation = useRef<string | undefined>(undefined);
  const pending = useRef<AbortController | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [cards, setCards] = useState<Card[]>([]);
  const [failure, setFailure] = useState<Failure>();
  const [busy, setBusy] = useState(false);

  useLayoutEffect(() => () => pending.current?.abort(), []);

  async function submit(turn: Turn) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    const { signal } = controller;
    const api = chatApi(transport, signal);
    setBusy(true);
    setFailure(undefined);
    let handoff: Card | undefined;
    try {
      const current = session.current ?? (await api.start());
      if (signal.aborted) return;
      session.current = current;
      const reply = await api.send(current, turn);
      if (signal.aborted) return;
      session.current = {
        session_id: current.session_id,
        context_version: reply.context_version,
      };
      if (reply.action === 'HANDOFF' || reply.action === 'ASK_CONFIRMATION') {
        const selected = reply.cards[0];
        const index = cards.findIndex((card) => sameOffer(card, selected));
        const expected = turn.suggestion_id ?? confirmation.current;
        if (
          index < 0 ||
          Date.parse(selected.start_at) <= Date.now() ||
          (expected && expected !== selected.suggestion_id) ||
          (reply.slots?.selection_index !== undefined &&
            reply.slots.selection_index !== index + 1)
        ) {
          throw new ChatError(409);
        }
        if (reply.action === 'HANDOFF') handoff = selected;
        else confirmation.current = selected.suggestion_id;
      }
      if (reply.action === 'PRESENT_OPTIONS') {
        confirmation.current = undefined;
        setCards(reply.cards);
      } else if (
        ![
          'RETRIEVE_FAQ',
          'RESPOND',
          'ASK_CONFIRMATION',
          'ASK_CLARIFICATION',
        ].includes(reply.action)
      ) {
        confirmation.current = undefined;
        setCards([]);
      }
      const lookup =
        reply.action === 'DATA_UNAVAILABLE' && isFaqUnavailable?.(reply)
          ? turn.text
          : undefined;
      setLines((old) => [
        ...old,
        {
          from: 'assistant',
          id: reply.message_id,
          text: reply.message,
          lookup,
        },
      ]);
    } catch (error) {
      if (signal.aborted) return;
      const status = error instanceof ChatError ? error.status : 0;
      if (status === 409 || (status === 404 && session.current)) {
        setCards([]);
        setFailure({
          message:
            'Phiên hoặc lịch đã thay đổi. Hãy tìm lại để xem giờ còn trống.',
        });
      } else if (status === 401 || status === 403) {
        setCards([]);
        setFailure({
          message: 'Bạn cần đăng nhập bằng tài khoản bệnh nhân để trò chuyện.',
        });
      } else if (status === 422) {
        setFailure({
          message: 'Tin nhắn chưa hợp lệ. Hãy bắt đầu lại với yêu cầu khác.',
        });
      } else {
        setFailure({ message: 'Chưa kết nối được với trợ lý.', retry: turn });
      }
    } finally {
      pending.current = null;
      if (!signal.aborted) setBusy(false);
    }
    if (handoff) onHandoff(handoff);
  }

  function send(text: string, card?: Card) {
    const message = text.trim();
    if (pending.current || failure || !message || message.length > 2000) return;
    setLines((old) => [...old, { from: 'user', text: message }]);
    void submit({
      text: message,
      locale: 'vi-VN',
      request_id: crypto.randomUUID(),
      context_version: session.current?.context_version ?? 0,
      ...(card && { suggestion_id: card.suggestion_id }),
    });
  }

  return {
    lines,
    cards,
    busy,
    send,
    failure,
    retry: () => {
      if (failure?.retry) void submit(failure.retry);
    },
  };
}
