import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { PatientChat } from '../src/app/PatientChat';
import type { GatewayTransport } from '../src/app/runtime';
import { ChatWidget } from '../src/features/chat/ChatWidget';
import type { Reply, Session, Turn } from '../src/features/chat/types';

const samples = JSON.parse(
  readFileSync(
    resolve('../../services/ai/data/chat_samples/conversation.json'),
    'utf8',
  ),
);
const session: Session = samples[0].response;
const turns: { body: Turn; response: Reply }[] = samples.slice(1, 6);
const [find, faq, update, explain, select] = turns;
const slot = find.response.cards[0];
const result = (data: unknown, status = 200) => Response.json(data, { status });
const start = () => result(session, 201);
const handoff: Reply = {
  ...select.response,
  context_version: 2,
  slots: { selection_index: 1 },
  cards: [slot],
};

beforeEach(() => {
  vi.spyOn(Date, 'now').mockReturnValue(
    Date.parse('2027-05-20T12:00:00+07:00'),
  );
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function mount(transport: GatewayTransport) {
  const onHandoff = vi.fn();
  const app = (userId: string) => (
    <MemoryRouter>
      <PatientChat
        session={{ userId, actorType: 'PATIENT', capabilities: [] }}
        transport={transport}
        onHandoff={onHandoff}
      />
    </MemoryRouter>
  );
  const view = render(app('first'));
  openChat();
  return { onHandoff, switchUser: () => view.rerender(app('second')) };
}

function openChat() {
  fireEvent.click(screen.getByRole('button', { name: 'Mở trợ lý lịch khám' }));
}
function send(text: string) {
  fireEvent.change(screen.getByRole('textbox', { name: 'Tin nhắn' }), {
    target: { value: text },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Gửi tin nhắn' }));
}
const choose = () => screen.findByRole('button', { name: /Chọn lịch 17:30/ });
const initial = () =>
  vi
    .fn<GatewayTransport>()
    .mockResolvedValueOnce(start())
    .mockResolvedValueOnce(result(find.response));

const clickButton = (name: string) =>
  fireEvent.click(screen.getByRole('button', { name }));
const reviewBox = () => screen.getByRole('checkbox', { name: /Cho phép nhóm/ });
const trainBox = () => screen.getByRole('checkbox', { name: /huấn luyện/ });

it('updates consent on the targeted earlier answer and clears the correction when withdrawn', async () => {
  const pending = () => result({ status: 'PENDING_REVIEW' }, 201);
  const transport = initial()
    .mockResolvedValueOnce(result(faq.response))
    .mockResolvedValueOnce(pending())
    .mockResolvedValueOnce(pending())
    .mockResolvedValueOnce(result({ status: 'RECORDED' }, 201));
  mount(transport);
  send(find.body.text);
  await choose();
  send(faq.body.text);
  await screen.findByText(faq.response.message);
  fireEvent.click(screen.getAllByRole('button', { name: 'Góp ý' })[0]);
  expect(reviewBox()).toHaveProperty('checked', false);
  expect(trainBox()).toHaveProperty('disabled', true);
  clickButton('Chưa hữu ích');
  fireEvent.click(reviewBox());
  const correction = screen.getByRole('textbox', { name: /Nội dung cần sửa/ });
  expect(correction).toHaveProperty('maxLength', 500);
  fireEvent.change(correction, { target: { value: '  Sai giờ  ' } });
  clickButton('Gửi góp ý');
  await screen.findByText('Đã gửi chờ duyệt');
  const original = {
    message_id: find.response.message_id,
    rating: 'NOT_HELPFUL',
    correction: 'Sai giờ',
    consent_to_review: true,
    consent_to_train: false,
  };
  const [path, init] = transport.mock.calls[3];
  expect(path).toBe('/api/v1/chat/feedback');
  expect(init?.method).toBe('POST');
  expect(new Headers(init?.headers).has('Authorization')).toBe(false);
  expect(JSON.parse(String(init?.body))).toEqual(original);
  clickButton('Sửa góp ý');
  fireEvent.click(trainBox());
  clickButton('Cập nhật góp ý');
  await screen.findByText('Đã gửi chờ duyệt');
  expect(JSON.parse(String(transport.mock.calls[4][1]?.body))).toEqual({
    ...original,
    consent_to_train: true,
  });
  clickButton('Sửa góp ý');
  fireEvent.click(reviewBox());
  expect(trainBox()).toHaveProperty('checked', false);
  expect(
    screen.queryByRole('textbox', { name: /Nội dung cần sửa/ }),
  ).toBeNull();
  clickButton('Cập nhật góp ý');
  await screen.findByText('Đã ghi nhận');
  expect(JSON.parse(String(transport.mock.calls[5][1]?.body))).toEqual({
    message_id: find.response.message_id,
    rating: 'NOT_HELPFUL',
    consent_to_review: false,
    consent_to_train: false,
  });
});

it.each([401, 403, 404, 422, 503])(
  'does not claim feedback success on HTTP %i',
  async (status) => {
    const transport = initial()
      .mockResolvedValueOnce(result({}, status))
      .mockResolvedValueOnce(result({ status: 'RECORDED' }, 201));
    mount(transport);
    send(find.body.text);
    await choose();
    clickButton('Góp ý');
    clickButton('Hữu ích');
    clickButton('Gửi góp ý');
    await screen.findByRole('alert');
    expect(screen.queryByText('Đã ghi nhận')).toBeNull();
    clickButton('Gửi góp ý');
    await screen.findByText('Đã ghi nhận');
    expect(transport.mock.calls[3][1]?.body).toBe(
      transport.mock.calls[2][1]?.body,
    );
  },
);

it('drops late feedback receipts on account switch', async () => {
  let finish!: (response: Response) => void;
  const transport = initial().mockReturnValueOnce(
    new Promise<Response>((resolve) => {
      finish = resolve;
    }),
  );
  const { switchUser } = mount(transport);
  send(find.body.text);
  await choose();
  clickButton('Góp ý');
  clickButton('Hữu ích');
  clickButton('Gửi góp ý');
  switchUser();
  expect(transport.mock.calls[2][1]?.signal?.aborted).toBe(true);
  openChat();
  await act(async () => finish(result({ status: 'RECORDED' }, 201)));
  expect(screen.queryByText('Đã ghi nhận')).toBeNull();
});

it.each([false, true])(
  'offers a new FAQ turn only for a confirmed outage (%s)',
  async (known) => {
    const unavailable = {
      ...find.response,
      action: 'DATA_UNAVAILABLE',
      cards: [],
      message: 'Thiếu dữ liệu.',
    };
    const transport = vi
      .fn<GatewayTransport>()
      .mockResolvedValueOnce(start())
      .mockResolvedValueOnce(result(unavailable))
      .mockResolvedValueOnce(result(faq.response));
    render(
      <MemoryRouter>
        <ChatWidget
          transport={transport}
          onHandoff={vi.fn()}
          isFaqUnavailable={known ? () => true : undefined}
        />
      </MemoryRouter>,
    );
    openChat();
    send(faq.body.text);
    await screen.findByText(unavailable.message);
    if (known) {
      clickButton('Tra lại');
      await screen.findByText(faq.response.message);
      const first = JSON.parse(String(transport.mock.calls[1][1]?.body));
      const next = JSON.parse(String(transport.mock.calls[2][1]?.body));
      expect(next).toEqual({
        ...first,
        context_version: 1,
        request_id: expect.any(String),
      });
      expect(next.request_id).not.toBe(first.request_id);
    }
    expect(screen.queryByText('Tra lại')).toBeNull();
  },
);

it('uses the registered patient widget and the latest card after FAQ and a price update', async () => {
  const transport = vi.fn<GatewayTransport>().mockResolvedValueOnce(start());
  for (const turn of turns)
    transport.mockResolvedValueOnce(result(turn.response));
  const { onHandoff } = mount(transport);
  expect(transport).not.toHaveBeenCalled();
  for (const turn of [find, faq, update, explain]) {
    send(turn.body.text);
    await screen.findByText(turn.response.message);
    expect(screen.getAllByRole('button', { name: /Chọn lịch/ })).toHaveLength(
      turn === find || turn === faq ? 2 : 3,
    );
    expect(onHandoff).not.toHaveBeenCalled();
  }
  expect(screen.getAllByText('Chưa giữ chỗ')).toHaveLength(3);
  expect(screen.getByText(update.response.cards[0].reason)).toBeTruthy();
  const card = await choose();
  fireEvent.click(card);
  fireEvent.click(card);
  await waitFor(() => expect(onHandoff).toHaveBeenCalledTimes(1));
  expect(onHandoff).toHaveBeenCalledWith(select.response.cards[0]);
  expect(transport).toHaveBeenCalledTimes(6);
  const ids = new Set<string>();
  transport.mock.calls.forEach(([url, init], i) => {
    expect(url).toBe('/api/v1' + samples[i].path);
    expect(init?.method).toBe('POST');
    expect(new Headers(init?.headers).has('Authorization')).toBe(false);
    const body = JSON.parse(String(init?.body));
    if (i === 0) expect(body).toEqual({ locale: 'vi-VN' });
    else {
      expect(body).toEqual({
        ...turns[i - 1].body,
        request_id: expect.any(String),
      });
      ids.add(body.request_id);
    }
  });
  expect(ids.size).toBe(5);
});

it('retries a lost response with the same request and no extra user line', async () => {
  const transport = vi
    .fn<GatewayTransport>()
    .mockResolvedValueOnce(start())
    .mockRejectedValueOnce(new TypeError('offline'))
    .mockResolvedValueOnce(result(find.response));
  mount(transport);
  send(find.body.text);
  fireEvent.click(await screen.findByText('Gửi lại'));
  await choose();
  expect(transport.mock.calls[2][1]?.body).toBe(
    transport.mock.calls[1][1]?.body,
  );
  expect(screen.getAllByText(find.body.text)).toHaveLength(1);
});

it.each([
  ['stale', () => result({}, 409)],
  ['wrong session', () => result({ ...handoff, session_id: slot.slot_id })],
  ['old version', () => result({ ...handoff, context_version: 1 })],
  [
    'different price',
    () => result({ ...handoff, cards: [{ ...slot, price: 350000 }] }),
  ],
  [
    'different card',
    () =>
      result({
        ...handoff,
        cards: [find.response.cards[1]],
        slots: { selection_index: 2 },
      }),
  ],
  ['multiple cards', () => result({ ...handoff, cards: find.response.cards })],
  ['no card', () => result({ ...handoff, cards: [] })],
] as const)(
  'blocks an unsafe handoff (%s) and clears obsolete suggestions',
  async (_, reply) => {
    const transport = initial().mockResolvedValueOnce(reply());
    const { onHandoff } = mount(transport);
    send(find.body.text);
    fireEvent.click(await choose());
    await screen.findByRole('alert');
    expect(screen.queryByRole('button', { name: /Chọn lịch/ })).toBeNull();
    expect(onHandoff).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText('Bắt đầu lại'));
    expect(screen.queryByText(find.body.text)).toBeNull();
  },
);

it.each([true, false])(
  'checks the card after confirmation (matches=%s)',
  async (matches) => {
    const transport = initial()
      .mockResolvedValueOnce(
        result({
          ...handoff,
          action: 'ASK_CONFIRMATION',
          message: 'Bạn muốn chọn lịch này?',
        }),
      )
      .mockResolvedValueOnce(
        result({
          ...handoff,
          context_version: 3,
          slots: { selection_index: matches ? 1 : 2 },
          cards: [matches ? slot : find.response.cards[1]],
        }),
      );
    const { onHandoff } = mount(transport);
    send(find.body.text);
    fireEvent.click(await choose());
    await screen.findByText('Bạn muốn chọn lịch này?');
    expect(onHandoff).not.toHaveBeenCalled();
    send('Đồng ý');
    if (matches) {
      await waitFor(() => expect(onHandoff).toHaveBeenCalledWith(slot));
    } else {
      await screen.findByRole('alert');
      expect(onHandoff).not.toHaveBeenCalled();
    }
  },
);

it('ignores empty input and returns focus when closing with Escape', () => {
  const transport = vi.fn<GatewayTransport>();
  mount(transport);
  send('   ');
  expect(transport).not.toHaveBeenCalled();
  fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Escape' });
  expect(document.activeElement).toBe(
    screen.getByRole('button', { name: 'Mở trợ lý lịch khám' }),
  );
});

it.each(['account', 'close'])(
  'ignores late selection after %s changes',
  async (mode) => {
    let finish!: (response: Response) => void;
    const transport = initial().mockReturnValueOnce(
      new Promise<Response>((resolve) => {
        finish = resolve;
      }),
    );
    const { onHandoff, switchUser } = mount(transport);
    send(find.body.text);
    fireEvent.click(await choose());
    if (mode === 'account') switchUser();
    else
      fireEvent.click(
        screen.getByRole('button', { name: 'Kết thúc trò chuyện' }),
      );
    expect(transport.mock.calls[2][1]?.signal?.aborted).toBe(true);
    openChat();
    await act(async () => finish(result(handoff)));
    expect(onHandoff).not.toHaveBeenCalled();
    expect(screen.queryByText(find.body.text)).toBeNull();
    expect(screen.queryByText(handoff.message)).toBeNull();
  },
);

it('offers manual booking while the gateway is unavailable', async () => {
  const transport = vi
    .fn<GatewayTransport>()
    .mockResolvedValueOnce(result({}, 503));
  mount(transport);
  fireEvent.click(screen.getByText('Cần mang giấy tờ gì?'));
  await screen.findByRole('alert');
  expect(
    screen.getByRole('link', { name: 'Tự tìm lịch khám' }).getAttribute('href'),
  ).toBe('/patient/appointments/new');
  expect(transport).toHaveBeenCalledTimes(1);
});
