import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, it, vi } from 'vitest';
import { bookingTarget } from '../src/app/bookingTarget';
import type { Handoff } from '../src/app/PatientChat';

it('opens step 2 with the newly selected 17:30 card from the AI fixture', () => {
  const path = resolve('../../services/ai/data/chat_samples/conversation.json');
  const cases = JSON.parse(readFileSync(path, 'utf8'));
  const reply = cases.find(
    (item: { name: string }) => item.name === 'select',
  ).response;
  expect(reply.action).toBe('HANDOFF');
  expect(reply.cards).toHaveLength(1);
  const card: Handoff = reply.cards[0];
  vi.spyOn(Date, 'now').mockReturnValue(
    Date.parse('2027-05-20T12:00:00+07:00'),
  );
  const target = bookingTarget(card, 'sample-patient');
  expect(target).not.toBeNull();
  const url = new URL(target!.url, 'https://example.test');
  expect(url.pathname).toBe('/patient/appointments/new');
  expect(Object.fromEntries(url.searchParams)).toEqual({
    step: '2',
    departmentId: card.department_id,
    serviceId: card.service_id,
    doctorId: card.doctor_id,
    date: '2027-05-21',
    slotId: card.slot_id,
  });
  expect(target!.state.ai).toMatchObject({
    owner: 'sample-patient',
    price: 280000,
    startAt: '2027-05-21T17:30:00+07:00',
    slotId: card.slot_id,
  });
});
