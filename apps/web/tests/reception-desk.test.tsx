import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import { ReceptionQueue } from '../src/features/appointment/pages/ReceptionQueue';
import type { AppointmentApi } from '../src/features/appointment/types';
import type { CatalogApi } from '../src/features/catalog/types';
import type { PatientApi, PatientProfile } from '../src/features/patient/types';

afterEach(cleanup);

const catalog: CatalogApi = {
  departments: vi
    .fn()
    .mockResolvedValue([
      { id: 'dep-1', name: 'Nội tổng quát', status: 'ACTIVE' },
    ]),
  services: vi.fn().mockResolvedValue([]),
  doctors: vi.fn().mockResolvedValue({
    items: [
      {
        id: 'doc-1',
        displayName: 'BS. Minh',
        departmentId: 'dep-1',
        status: 'ACTIVE',
      },
    ],
    total: 1,
  }),
} as unknown as CatalogApi;

const patientA: PatientProfile = {
  id: '00000000-0000-4000-8000-000000000001',
  fullName: 'Nguyễn Văn A',
  birthDate: '1990-01-01',
  sex: 'MALE',
  contactPhone: '0901111111',
  relation: 'SELF',
  version: 1,
};

const patientB: PatientProfile = {
  id: '00000000-0000-4000-8000-000000000002',
  fullName: 'Trần Thị B',
  birthDate: '1992-05-05',
  sex: 'FEMALE',
  contactPhone: '0902222222',
  relation: 'SELF',
  version: 1,
};

it('shows 3 unified reception tabs, daily KPI cards, patient names, status actions, and inline check-in dialog', async () => {
  const nowIso = new Date().toISOString();
  const listReceptionAppointments = vi.fn().mockResolvedValue({
    items: [
      {
        appointmentId: 'apt-ready',
        state: 'CONFIRMED',
        chargeStatus: 'PAID',
        appointment: {
          id: 'apt-ready',
          patientId: patientA.id,
          doctorId: 'doc-1',
          room: 'P101',
          startAt: nowIso,
          state: 'CONFIRMED',
          chargeStatus: 'PAID',
          version: 2,
        },
      },
      {
        appointmentId: 'apt-unpaid',
        state: 'PENDING_PAYMENT',
        chargeStatus: 'OPEN',
        appointment: {
          id: 'apt-unpaid',
          patientId: patientB.id,
          doctorId: 'doc-1',
          room: 'P102',
          startAt: nowIso,
          state: 'PENDING_PAYMENT',
          chargeStatus: 'OPEN',
          version: 1,
        },
      },
      {
        appointmentId: 'apt-done',
        state: 'CHECKED_IN',
        chargeStatus: 'PAID',
        appointment: {
          id: 'apt-done',
          patientId: patientA.id,
          doctorId: 'doc-1',
          room: 'P101',
          startAt: nowIso,
          state: 'CHECKED_IN',
          chargeStatus: 'PAID',
          version: 3,
        },
      },
    ],
    total: 3,
    page: 1,
    limit: 20,
    date: '2027-01-02',
    summary: {
      total: 42,
      waitingArrival: 12,
      checkedIn: 27,
      noShow: 3,
      byState: {
        CONFIRMED: 10,
        PENDING_PAYMENT: 2,
        CHECKED_IN: 27,
        NO_SHOW: 3,
      },
    },
  });
  const checkIn = vi.fn().mockResolvedValue({
    ticketId: 'aaaa1111-2222-4333-8444-555566667777',
    appointmentId: 'apt-ready',
    ticketType: 'FIRST',
    state: 'WAITING',
    version: 1,
  });
  const getById = vi
    .fn()
    .mockImplementation(async (id: string) =>
      id === patientA.id ? patientA : patientB,
    );
  const api = {
    listReceptionAppointments,
    listAppointments: vi.fn(),
    getAppointment: vi.fn(),
    checkIn,
  } as unknown as AppointmentApi;

  render(
    <MemoryRouter initialEntries={['/staff/reception']}>
      <ReceptionQueue
        api={api}
        catalog={catalog}
        patientApi={{ getById } as unknown as PatientApi}
      />
    </MemoryRouter>,
  );

  // 3 main tabs only
  const nav = screen.getByRole('navigation', { name: 'Nghiệp vụ tiếp đón' });
  expect(
    within(nav)
      .getAllByRole('button')
      .map((b) => b.textContent),
  ).toEqual(['Bàn tiếp đón', 'Đặt lịch hộ', 'Quản lý hàng chờ']);

  // KPI cards and resolved patient names
  const kpis = await screen.findByLabelText('Thống kê lịch hẹn trong ngày');
  expect(kpis.textContent).toContain('42');
  expect(kpis.textContent).toContain('12');
  expect(kpis.textContent).toContain('27');
  expect(kpis.textContent).toContain('3');

  await screen.findAllByText('Nguyễn Văn A');
  await screen.findByText('Trần Thị B');
  // Deduplicated profile lookup: patientA appears twice in rows but fetched once
  expect(getById).toHaveBeenCalledTimes(2);

  // Distinct row actions: Check-in / Chi tiết / Đã nhận
  const checkInRowBtn = screen.getByRole('button', { name: 'Check-in' });
  expect(screen.getByRole('button', { name: 'Chi tiết' })).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Đã nhận' })).toBeTruthy();

  // Clicking Check-in opens inline dialog and refreshes daily list after check-in
  fireEvent.click(checkInRowBtn);
  const dialog = await screen.findByRole('dialog');
  fireEvent.click(
    within(dialog).getByRole('button', { name: 'Xác nhận check-in' }),
  );
  await waitFor(() => expect(checkIn).toHaveBeenCalledTimes(1));
  await waitFor(() =>
    expect(listReceptionAppointments).toHaveBeenCalledTimes(2),
  );

  // Filter by state triggers backend query
  fireEvent.click(within(dialog).getByRole('button', { name: 'Đóng' }));
  fireEvent.change(screen.getByLabelText('Trạng thái'), {
    target: { value: 'CONFIRMED' },
  });
  await waitFor(() =>
    expect(listReceptionAppointments).toHaveBeenLastCalledWith(
      expect.objectContaining({ state: 'CONFIRMED', page: 1 }),
      expect.any(AbortSignal),
    ),
  );
});

it('maps legacy tab=r04 directly to the unified queue management view with dispatch controls and sequential numbering', async () => {
  const api = {
    listQueue: vi.fn().mockResolvedValue({
      items: [
        {
          ticketId: 'bbbb1111-2222-4333-8444-555566667777',
          appointmentId: 'apt-1',
          patientId: patientA.id,
          doctorId: 'doc-1',
          room: 'P101',
          ticketType: 'RETURN',
          state: 'WAITING',
          version: 1,
        },
      ],
      total: 1,
    }),
    getAppointment: vi.fn(),
    callNext: vi.fn(),
  } as unknown as AppointmentApi;

  render(
    <MemoryRouter initialEntries={['/staff/reception?tab=r04&doctorId=doc-1']}>
      <ReceptionQueue
        api={api}
        catalog={catalog}
        patientApi={
          {
            getById: vi.fn().mockResolvedValue(patientA),
          } as unknown as PatientApi
        }
      />
    </MemoryRouter>,
  );

  expect(
    await screen.findByRole('heading', { name: 'Quản lý hàng chờ' }),
  ).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Gọi số tiếp' })).toBeTruthy();
  await screen.findByText('001');
  await screen.findByText(/Nguyễn Văn A/);
  expect(screen.getByText('Quay lại')).toBeTruthy();
});
