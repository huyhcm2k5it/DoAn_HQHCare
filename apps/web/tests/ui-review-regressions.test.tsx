import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { PrescriptionQueue } from '../src/features/pharmacy/pages/PrescriptionQueue';
import { PatientHome } from '../src/features/patient/pages/PatientHome';
import { AvailableSlots } from '../src/features/appointment/pages/AvailableSlots';
import { clearAuthSession } from '../src/app/runtime';
import type { PharmacyApi } from '../src/features/pharmacy/types';
import type { CatalogApi } from '../src/features/catalog/types';
import type { AppointmentApi } from '../src/features/appointment/types';

afterEach(() => {
  cleanup();
  sessionStorage.clear();
});
const rx = '11111111-1111-4111-8111-111111111111';
const remembered = { id: rx, search: 'queuePage=2' };
function pharmacy() {
  return {
    queue: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    detail: vi.fn().mockResolvedValue({
      prescriptionId: rx,
      revision: 1,
      latestHoldState: 'DISPENSED',
      dispensedAt: '2027-01-01T00:00:00Z',
      view: 'PHARMACY',
      prescription: {
        id: rx,
        prescriptionId: rx,
        patientId: 'p1',
        revision: 1,
        itemsSnapshot: [],
      },
      stock: [],
      holds: [],
    }),
  } as unknown as PharmacyApi;
}
function pharmacyTree(
  api: PharmacyApi,
  viewerId: string,
  initial = '/staff/pharmacy',
) {
  const element = <PrescriptionQueue api={api} viewerId={viewerId} />;
  return (
    <MemoryRouter initialEntries={[initial]}>
      <Routes>
        <Route path="/staff/pharmacy" element={element} />
        <Route
          path="/staff/pharmacy/prescriptions/:prescriptionId"
          element={element}
        />
      </Routes>
    </MemoryRouter>
  );
}
it('offers a remembered prescription without auto-opening it', async () => {
  sessionStorage.setItem(
    'hqh_pharmacy_last_rx:staff-a',
    JSON.stringify(remembered),
  );
  const api = pharmacy();
  render(pharmacyTree(api, 'staff-a'));
  await screen.findByText('Không có toa chờ cấp');
  const reopen = await screen.findByRole('link', {
    name: 'Mở lại toa vừa xem',
  });
  expect(api.detail).not.toHaveBeenCalled();
  expect(reopen.getAttribute('href')).toContain(rx);
  fireEvent.click(reopen);
  await waitFor(() => expect(api.detail).toHaveBeenCalled());
});
it('stays on the queue when returning from a selected prescription', async () => {
  const api = pharmacy();
  render(pharmacyTree(api, 'staff-a', '/staff/pharmacy/prescriptions/' + rx));
  const back = await screen.findByRole('link', { name: '← Hàng chờ' });
  fireEvent.click(back);
  await screen.findByText('Chọn toa cần cấp phát');
  expect(screen.queryByRole('link', { name: '← Hàng chờ' })).toBeNull();
});
it('does not restore another account selection and clears it on logout', async () => {
  sessionStorage.setItem(
    'hqh_pharmacy_last_rx:staff-a',
    JSON.stringify(remembered),
  );
  sessionStorage.setItem('hqh_pharmacy_last_rx', JSON.stringify(remembered));
  sessionStorage.setItem('unrelated', 'keep');
  const api = pharmacy();
  const view = render(pharmacyTree(api, 'staff-a'));
  await screen.findByRole('link', { name: 'Mở lại toa vừa xem' });
  view.rerender(pharmacyTree(api, 'staff-b'));
  await waitFor(() =>
    expect(
      screen.queryByRole('link', { name: 'Mở lại toa vừa xem' }),
    ).toBeNull(),
  );
  expect(api.detail).not.toHaveBeenCalled();
  clearAuthSession();
  expect(sessionStorage.getItem('hqh_pharmacy_last_rx:staff-a')).toBeNull();
  expect(sessionStorage.getItem('hqh_pharmacy_last_rx')).toBeNull();
  expect(sessionStorage.getItem('unrelated')).toBe('keep');
});
const department = { id: 'dep-1', name: 'Nội tổng quát', status: 'ACTIVE' };
const doctor = {
  id: 'doc-selected',
  displayName: 'BS. Được chọn',
  departmentId: 'dep-1',
  status: 'ACTIVE',
};
const service = {
  id: 'svc-1',
  name: 'Khám tổng quát',
  departmentId: 'dep-1',
  status: 'ACTIVE',
  price: { amountVnd: 100000 },
};
function catalog() {
  return {
    departments: vi.fn().mockResolvedValue([department]),
    services: vi.fn().mockResolvedValue([service]),
    doctors: vi.fn().mockResolvedValue({ items: [doctor], total: 1 }),
  } as unknown as CatalogApi;
}
it('passes the featured doctor and department into the booking URL', async () => {
  render(
    <MemoryRouter>
      <PatientHome catalogApi={catalog()} />
    </MemoryRouter>,
  );
  const heading = await screen.findByText(doctor.displayName);
  const card = heading.closest('article')!;
  const link = within(card).getByRole('link', { name: 'Đặt lịch khám' });
  const url = new URL(link.getAttribute('href')!, 'http://localhost');
  expect(url.searchParams.get('doctorId')).toBe(doctor.id);
  expect(url.searchParams.get('departmentId')).toBe(department.id);
});
function LocationProbe() {
  const at = useLocation();
  return <output aria-label="Booking URL">{at.search}</output>;
}
it('keeps the chosen doctor after selecting a compatible service, including doctors outside the first page', async () => {
  const c = catalog();
  c.doctors = vi.fn().mockImplementation(async (_dept, page) => ({
    items: page === 2 ? [doctor] : [],
    total: 21,
  }));
  const api = {
    listAvailable: vi.fn().mockResolvedValue([]),
  } as unknown as AppointmentApi;
  render(
    <MemoryRouter
      initialEntries={[
        '/patient/appointments/new?departmentId=dep-1&doctorId=doc-selected',
      ]}
    >
      <LocationProbe />
      <AvailableSlots api={api} catalog={c} />
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByRole('button', { name: 'Chọn dịch vụ' }));
  await waitFor(() =>
    expect(screen.getByLabelText('Booking URL').textContent).toContain(
      'doctorId=doc-selected',
    ),
  );
  expect(screen.getByLabelText('Booking URL').textContent).toContain(
    'serviceId=svc-1',
  );
  await waitFor(() =>
    expect(api.listAvailable).toHaveBeenCalledWith(
      expect.objectContaining({ doctorId: doctor.id, serviceId: service.id }),
      expect.any(AbortSignal),
    ),
  );
});
it('drops a doctor when the user selects a service from a different department', async () => {
  const c = catalog();
  c.services = vi
    .fn()
    .mockResolvedValue([{ ...service, departmentId: 'dep-2' }]);
  const api = {
    listAvailable: vi.fn().mockResolvedValue([]),
  } as unknown as AppointmentApi;
  render(
    <MemoryRouter
      initialEntries={[
        '/patient/appointments/new?departmentId=dep-1&doctorId=doc-selected',
      ]}
    >
      <LocationProbe />
      <AvailableSlots api={api} catalog={c} />
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByRole('button', { name: 'Chọn dịch vụ' }));
  await waitFor(() =>
    expect(screen.getByLabelText('Booking URL').textContent).not.toContain(
      'doctorId=',
    ),
  );
});
