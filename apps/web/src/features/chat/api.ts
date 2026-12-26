import type { GatewayTransport } from '../../app/runtime';
import type {
  Card,
  FeedbackBody,
  Receipt,
  Reply,
  Session,
  Turn,
} from './types';

export class ChatError extends Error {
  constructor(readonly status: number) {
    super('Chat request failed');
  }
}

const uuid = /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i;
const text = (s: unknown) => typeof s === 'string' && s.trim().length > 0;
const isId = (s: unknown) => typeof s === 'string' && uuid.test(s);

function validCard(card: Card) {
  return (
    card &&
    [
      card.suggestion_id,
      card.department_id,
      card.doctor_id,
      card.service_id,
      card.slot_id,
    ].every(isId) &&
    [card.doctor_name, card.facility, card.reason, card.start_at].every(text) &&
    card.source === 'CA-003+AP-004' &&
    /T.+(Z|[+-]\d\d:\d\d)$/i.test(card.start_at) &&
    Number.isFinite(Date.parse(card.start_at)) &&
    Number.isSafeInteger(card.price) &&
    card.price >= 0
  );
}

export function chatApi(transport: GatewayTransport, signal: AbortSignal) {
  async function post(
    path: string,
    body: Turn | FeedbackBody | { locale: 'vi-VN' },
    status: number,
  ) {
    const response = await transport('/api/v1/chat/' + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal,
    });
    if (response.status !== status) throw new ChatError(response.status);
    return response.json();
  }

  return {
    async start(): Promise<Session> {
      const data = await post('sessions', { locale: 'vi-VN' }, 201);
      if (!isId(data?.session_id) || data.context_version !== 0)
        throw new ChatError(502);
      return data;
    },
    async send(session: Session, turn: Turn): Promise<Reply> {
      const data: Reply = await post(
        'sessions/' + session.session_id + '/messages',
        turn,
        200,
      );
      if (
        data?.session_id !== session.session_id ||
        data.context_version !== turn.context_version + 1 ||
        !isId(data.message_id) ||
        !text(data.message) ||
        !text(data.action) ||
        !data.slots ||
        typeof data.slots !== 'object' ||
        Array.isArray(data.slots) ||
        !Array.isArray(data.cards) ||
        !data.cards.every(validCard) ||
        new Set(data.cards.map((c) => c.suggestion_id)).size !==
          data.cards.length
      )
        throw new ChatError(409);
      const count = data.cards.length;
      if (
        data.action === 'PRESENT_OPTIONS'
          ? count < 1 || count > 3
          : ['HANDOFF', 'ASK_CONFIRMATION'].includes(data.action)
            ? count !== 1
            : count !== 0
      )
        throw new ChatError(409);
      return data;
    },
    async feedback(body: FeedbackBody): Promise<Receipt> {
      const data = await post('feedback', body, 201);
      if (data?.status !== 'RECORDED' && data?.status !== 'PENDING_REVIEW')
        throw new ChatError(502);
      return data;
    },
  };
}
