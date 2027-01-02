import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import { PatientHome } from '../src/features/patient/pages/PatientHome';
import type { PatientApi } from '../src/features/patient/types';
import type { AppointmentApi } from '../src/features/appointment/types';

afterEach(cleanup);

it('renders all 8 patient portal action cards and shows the nearest upcoming appointment in the side card', async () => {
  const future = new Date(Date.now() + 2 * 3600_000).toISOString();
  const patientApi = {
    list: vi.fn().mockResolvedValue({
      items: [
        {
          id: 'p-1',
          fullName: 'Nguyễn Minh An',
          birthDate: '1995-03-15',
          relation: 'SELF',
          active: true,
        },
      ],
      total: 1,
    }),
  } as unknown as PatientApi;
  const appointmentApi = {
    listAppointments: vi.fn().mockImplementation(async (_id, _sig, q) =>
      q?.state === 'CONFIRMED'
        ? {
            items: [
              {
                appointmentId: '11111111-1111-4111-8111-111111111111',
                state: 'CONFIRMED',
                appointment: { startAt: future, room: 'P201' },
              },
            ],
            total: 1,
          }
        : { items: [], total: 0 },
    ),
  } as unknown as AppointmentApi;

  render(
    <MemoryRouter initialEntries={['/patient/home']}>
      <PatientHome patientApi={patientApi} appointmentApi={appointmentApi} />
    </MemoryRouter>,
  );

  const nav = screen.getByRole('navigation', { name: 'Tiện ích bệnh nhân' });
  const links = within(nav).getAllByRole('link');
  expect(links).toHaveLength(8);
  expect(links.map((el) => el.getAttribute('href'))).toEqual([
    '/patient/appointments/new',
    '/patient/appointments',
    '/patient/profiles',
    '/patient/lab-results',
    '/patient/medical-records',
    '/patient/medications',
    '/patient/billing',
    '/notifications',
  ]);

  const upcomingCard = screen.getByLabelText('Lịch khám sắp tới');
  await within(upcomingCard).findByText('Nguyễn Minh An');
  expect(within(upcomingCard).getByText('P201')).toBeTruthy();
  expect(within(upcomingCard).getByText('Đã xác nhận')).toBeTruthy();
});

it('shows login prompt when unauthenticated and opens chat launcher or falls back to booking when clicking AI guidance', () => {
  const launcherClick = vi.fn();
  render(
    <MemoryRouter initialEntries={['/patient/home']}>
      <button type="button" className="hqh-chat-launch" onClick={launcherClick}>
        Hỏi trợ lý
      </button>
      <Routes>
        <Route path="/patient/home" element={<PatientHome />} />
        <Route
          path="/patient/appointments/new"
          element={<p>Manual booking</p>}
        />
      </Routes>
    </MemoryRouter>,
  );

  expect(screen.getByRole('link', { name: 'Đăng nhập ngay' })).toBeTruthy();
  fireEvent.click(
    screen.getByRole('button', {
      name: /Chưa biết chọn chuyên khoa/i,
    }),
  );
  expect(launcherClick).toHaveBeenCalledTimes(1);
});

it('falls back to manual booking when AI chat launcher is not mounted', async () => {
  render(
    <MemoryRouter initialEntries={['/patient/home']}>
      <Routes>
        <Route path="/patient/home" element={<PatientHome />} />
        <Route
          path="/patient/appointments/new"
          element={<p>Manual booking</p>}
        />
      </Routes>
    </MemoryRouter>,
  );

  fireEvent.click(
    screen.getByRole('button', {
      name: /Chưa biết chọn chuyên khoa/i,
    }),
  );
  expect(await screen.findByText('Manual booking')).toBeTruthy();
});
