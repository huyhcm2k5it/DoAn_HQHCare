import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import { AppLayout } from '../src/app/App';
import type { WebSession } from '../src/app/runtime';

afterEach(cleanup);
const toggle = { name: 'Chuyển không gian làm việc' };
const staff: WebSession = {
  userId: 'staff-904',
  actorType: 'STAFF',
  capabilities: [
    'ADMIN',
    'RECEPTION',
    'CASHIER',
    'PHARMACY',
    'LAB_TECH',
    'LAB_REVIEW',
  ],
};
function show(session: WebSession, path = '/staff/summary') {
  const transport = vi.fn(async () =>
    Response.json({ data: { items: [], total: 0, unread: 0 } }),
  );
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<AppLayout session={session} transport={transport} />}>
          <Route path="/staff/summary" element={<h1>Trang quản trị</h1>} />
          <Route path="/staff/cashier" element={<h1>Trang thu ngân</h1>} />
          <Route path="*" element={<h1>Trang khác</h1>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
  return transport;
}
function open() {
  fireEvent.click(screen.getByRole('button', toggle));
  return within(
    screen.getByRole('navigation', { name: 'Không gian làm việc' }),
  );
}
it('switches between admin and cashier without logging in again', async () => {
  const transport = show(staff);
  const menu = open();
  expect(menu.getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual([
    '/staff/summary',
    '/staff/reception',
    '/staff/diagnostic',
    '/staff/cashier',
    '/staff/pharmacy',
  ]);
  fireEvent.click(menu.getByRole('link', { name: 'Thu ngân & viện phí' }));
  await screen.findByRole('heading', { name: 'Trang thu ngân' });
  expect(screen.getByRole('button', toggle).getAttribute('aria-expanded')).toBe(
    'false',
  );
  const other = open();
  expect(other.getByRole('link', { current: 'location' }).textContent).toBe(
    'Thu ngân & viện phí',
  );
  fireEvent.click(other.getByRole('link', { name: 'Quản trị hệ thống' }));
  await screen.findByRole('heading', { name: 'Trang quản trị' });
  expect(transport.mock.calls.flat().join(' ')).not.toContain('/auth/login');
});
it('limits links to permitted workspaces and supports dismissal', () => {
  show(
    { ...staff, capabilities: ['LAB_REVIEW', 'PHARMACY'] },
    '/staff/pharmacy/stock',
  );
  const menu = open();
  expect(menu.getAllByRole('link').map((a) => a.textContent)).toEqual([
    'Phòng xét nghiệm',
    'Quầy dược',
  ]);
  const current = menu.getByRole('link', { current: 'location' });
  expect(current.textContent).toBe('Quầy dược');
  fireEvent.keyDown(current, { key: 'Escape' });
  expect(document.activeElement).toBe(screen.getByRole('button', toggle));
  open();
  fireEvent.pointerDown(document.body);
  expect(screen.getByRole('button', toggle).getAttribute('aria-expanded')).toBe(
    'false',
  );
});
it.each([['ADMIN'], ['LAB_TECH', 'LAB_REVIEW'], ['RECEPTION']])(
  'hides the switcher for a single workspace (%s)',
  (...capabilities) => {
    show({ ...staff, capabilities });
    expect(screen.queryByRole('button', toggle)).toBeNull();
  },
);
