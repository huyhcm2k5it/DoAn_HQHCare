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

function renderDesk(
  ids: string[],
  getById = vi.fn().mockResolvedValue(patientB),
) {
  const listReceptionAppointments = vi.fn().mockResolvedValue({
    items: ids.map((patientId, i) => ({
      appointmentId: 'daily-' + i,
      state: 'CONFIRMED',
      chargeStatus: 'PAID',
      appointment: {
        patientId,
        startAt: new Date().toISOString(),
        version: 1,
        room: 'P999',
      },
    })),
    total: ids.length,
    summary: {
      total: ids.length,
      checkedIn: 0,
      waitingArrival: ids.length,
      noShow: 0,
      byState: {},
    },
  });
  const listAppointments = vi.fn().mockResolvedValue({ items: [], total: 0 });
  const search = vi.fn().mockResolvedValue({ items: [patientA], total: 1 });
  const checkIn = vi.fn();
  render(
    <MemoryRouter>
      <ReceptionQueue
        api={
          {
            listReceptionAppointments,
            listAppointments,
            checkIn,
          } as unknown as AppointmentApi
        }
        patientApi={{ getById, search } as unknown as PatientApi}
      />
    </MemoryRouter>,
  );
  return { listReceptionAppointments, listAppointments, getById, checkIn };
}

it('keeps the searched patient separate when viewing a different daily appointment', async () => {
  const { getById, listAppointments } = renderDesk([patientB.id]);
  await screen.findByText(patientB.fullName);
  fireEvent.change(screen.getByRole('textbox'), {
    target: { value: patientA.contactPhone },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Tra cứu' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Xem lịch hẹn' }));
  const title = 'Lịch hẹn của ' + patientA.fullName;
  await screen.findByText(title);
  fireEvent.click(screen.getByRole('button', { name: 'Check-in' }));
  const dialog = within(await screen.findByRole('dialog'));
  expect(dialog.getByText(patientB.fullName)).toBeTruthy();
  expect(dialog.queryByText(patientA.fullName)).toBeNull();
  fireEvent.click(dialog.getByRole('button', { name: 'Đóng' }));
  expect(screen.getByText(title)).toBeTruthy();
  expect(listAppointments.mock.calls.map(([id]) => id)).toEqual([patientA.id]);
  expect(getById).toHaveBeenCalledTimes(1);
});

it('removes stale rows and counters after a filter error and retries the current filter', async () => {
  const { listReceptionAppointments } = renderDesk([patientB.id]);
  await screen.findByText(patientB.fullName);
  listReceptionAppointments.mockRejectedValueOnce(
    new Error('Lỗi tải lịch mới'),
  );
  fireEvent.change(screen.getByLabelText('Trạng thái'), {
    target: { value: 'CONFIRMED' },
  });
  await screen.findByText('Lỗi tải lịch mới');
  expect(screen.queryByText('P999')).toBeNull();
  expect(screen.queryByRole('button', { name: 'Check-in' })).toBeNull();
  expect(screen.queryByLabelText('Thống kê lịch hẹn trong ngày')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Thử tải lại' }));
  await screen.findByText('P999');
  expect(listReceptionAppointments).toHaveBeenLastCalledWith(
    expect.objectContaining({ state: 'CONFIRMED', page: 1 }),
    expect.any(AbortSignal),
  );
});

it('limits profile reads, deduplicates a full page and retries failed reads on refresh', async () => {
  let active = 0;
  let peak = 0;
  let firstRead = true;
  const getById = vi.fn(async (id: string) => {
    active++;
    peak = Math.max(peak, active);
    await new Promise((resolve) => setTimeout(resolve, 5));
    active--;
    if (id === 'id-0' && firstRead) {
      firstRead = false;
      throw new Error('offline');
    }
    return { ...patientB, id, fullName: 'Tên ' + id };
  });
  const ids = Array.from({ length: 19 }, (_, i) => 'id-' + i);
  renderDesk([...ids, ids[1]], getById);
  await screen.findByText('Tên id-18');
  expect(peak).toBe(4);
  expect(getById).toHaveBeenCalledTimes(19);
  expect(screen.queryByText('Tên id-0')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Làm mới' }));
  await screen.findByText('Tên id-0');
  expect(getById).toHaveBeenCalledTimes(20);
});

it('blocks check-in if Patient returns a different person', async () => {
  const { checkIn } = renderDesk(
    [patientB.id],
    vi.fn().mockResolvedValue(patientA),
  );
  fireEvent.click(await screen.findByRole('button', { name: 'Check-in' }));
  const dialog = within(await screen.findByRole('dialog'));
  await dialog.findByRole('alert');
  expect(
    dialog.queryByText('Chưa xác nhận đã thanh toán phí khám.'),
  ).toBeNull();
  expect(dialog.getByText(/Cần đối chiếu đúng hồ sơ/)).toBeTruthy();
  expect(dialog.queryByText(patientA.fullName)).toBeNull();
  const button = dialog.getByRole('button', { name: 'Xác nhận check-in' });
  expect(button.hasAttribute('disabled')).toBe(true);
  fireEvent.click(button);
  expect(checkIn).not.toHaveBeenCalled();
});

it('expires cached names on reload and ignores an earlier filter response arriving late', async () => {
  const { getById, listReceptionAppointments } = renderDesk([patientB.id]);
  await screen.findByText(patientB.fullName);
  const oldPage = await listReceptionAppointments.mock.results[0].value;
  const clock = vi.spyOn(Date, 'now').mockReturnValue(Date.now() + 61_000);
  try {
    getById.mockResolvedValue({ ...patientB, fullName: 'Tên đã cập nhật' });
    fireEvent.click(screen.getByRole('button', { name: 'Làm mới' }));
    await screen.findByText('Tên đã cập nhật');
    expect(getById).toHaveBeenCalledTimes(2);
  } finally {
    clock.mockRestore();
  }

  let resolveOld!: (page: unknown) => void;
  const delayed = new Promise((resolve) => {
    resolveOld = resolve;
  });
  listReceptionAppointments.mockReturnValueOnce(delayed).mockResolvedValueOnce({
    ...oldPage,
    items: [],
    total: 0,
  });
  const stateFilter = screen.getByLabelText('Trạng thái');
  fireEvent.change(stateFilter, { target: { value: 'CONFIRMED' } });
  expect(screen.queryByText('P999')).toBeNull();
  fireEvent.change(stateFilter, { target: { value: 'CHECKED_IN' } });
  await screen.findByText(/0 lịch khớp bộ lọc/);
  resolveOld(oldPage);
  await delayed;
  expect(listReceptionAppointments.mock.calls[2][1].aborted).toBe(true);
  expect(screen.queryByText('P999')).toBeNull();
});

it('waits for the matching patient before allowing a slow check-in', async () => {
  let finish!: (value: PatientProfile) => void;
  const slowRead = new Promise<PatientProfile>((resolve) => {
    finish = resolve;
  });
  const { checkIn } = renderDesk(
    [patientB.id],
    vi.fn().mockReturnValue(slowRead),
  );
  fireEvent.click(await screen.findByRole('button', { name: 'Check-in' }));
  const dialog = within(await screen.findByRole('dialog'));
  const confirm = dialog.getByRole('button', { name: 'Xác nhận check-in' });
  expect(confirm.hasAttribute('disabled')).toBe(true);
  fireEvent.click(confirm);
  expect(checkIn).not.toHaveBeenCalled();
  finish(patientB);
  await dialog.findByRole('heading', { name: patientB.fullName });
  expect(confirm.hasAttribute('disabled')).toBe(false);
});
