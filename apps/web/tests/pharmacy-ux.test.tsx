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
import { PrescriptionQueue } from '../src/features/pharmacy/pages/PrescriptionQueue';
import { StockPage } from '../src/features/pharmacy/pages/StockPage';
import type { PharmacyApi } from '../src/features/pharmacy/types';
import type { PatientApi } from '../src/features/patient/types';

afterEach(cleanup);

it('renders hold status badges, sequential order, scope tabs, holdState filter, and quick local search in PrescriptionQueue', async () => {
  const queue = vi.fn().mockResolvedValue({
    items: [
      {
        id: 'aaaa1111-1111-4111-8111-111111111111',
        prescriptionId: 'aaaa1111-1111-4111-8111-111111111111',
        revision: 1,
        patientId: 'p-1',
        latestHoldState: 'COMMITTED',
        itemsSnapshot: [{ medicineCode: 'MED-1', quantity: 2 }],
      },
      {
        id: 'bbbb2222-2222-4222-8222-222222222222',
        prescriptionId: 'bbbb2222-2222-4222-8222-222222222222',
        revision: 1,
        patientId: 'p-2',
        latestHoldState: 'NOT_HELD',
        itemsSnapshot: [{ medicineCode: 'MED-2', quantity: 1 }],
      },
    ],
    total: 2,
  });
  const api = { queue } as unknown as PharmacyApi;
  const patientApi = {
    getById: vi.fn().mockImplementation(async (id: string) => ({
      id,
      fullName: id === 'p-1' ? 'Nguyễn Minh Anh' : 'Trần Quốc Bảo',
      birthDate: '1991-02-03',
      sex: 'FEMALE',
    })),
  } as unknown as PatientApi;

  render(
    <MemoryRouter initialEntries={['/staff/pharmacy']}>
      <PrescriptionQueue api={api} patientApi={patientApi} />
    </MemoryRouter>,
  );

  await screen.findByText('Nguyễn Minh Anh');
  await screen.findByText('Trần Quốc Bảo');
  expect(screen.getByText('001')).toBeTruthy();
  expect(screen.getByText('002')).toBeTruthy();
  const list = screen.getByLabelText('Danh sách toa chờ cấp');
  expect(within(list).getByText('Sẵn sàng cấp phát')).toBeTruthy();
  expect(within(list).getByText('Chưa giữ thuốc')).toBeTruthy();

  // Quick local filter narrows by patient name
  fireEvent.change(screen.getByLabelText('Lọc nhanh trên trang'), {
    target: { value: 'Minh Anh' },
  });
  expect(screen.getByText('Nguyễn Minh Anh')).toBeTruthy();
  expect(screen.queryByText('Trần Quốc Bảo')).toBeNull();

  // Hold state filter calls PH-003 with holdState
  fireEvent.change(screen.getByLabelText('Lọc nhanh trên trang'), {
    target: { value: '' },
  });
  fireEvent.change(screen.getByLabelText('Trạng thái giữ thuốc'), {
    target: { value: 'COMMITTED' },
  });
  await waitFor(() =>
    expect(queue).toHaveBeenLastCalledWith(1, expect.any(AbortSignal), {
      scope: 'pending',
      holdState: 'COMMITTED',
    }),
  );

  // Switching to Đã cấp phát calls PH-003 with scope=dispensed
  fireEvent.click(screen.getByRole('tab', { name: 'Đã cấp phát' }));
  await waitFor(() =>
    expect(queue).toHaveBeenLastCalledWith(1, expect.any(AbortSignal), {
      scope: 'dispensed',
      holdState: '',
    }),
  );
});

it('shows colored stock badges, total pages, and inline quick receipt directly from a stock row', async () => {
  const receiveStock = vi.fn().mockResolvedValue({
    stockReceiptId: 'cccc3333-3333-4333-8333-333333333333',
    medicineId: 'med-empty',
    onHand: 15,
    available: 15,
  });
  const stock = vi.fn().mockResolvedValue({
    items: [
      {
        medicineId: 'med-empty',
        medicineCode: 'MED-01',
        name: 'Paracetamol 500mg',
        onHand: 0,
        reserved: 0,
        available: 0,
        version: 1,
      },
      {
        medicineId: 'med-low',
        medicineCode: 'MED-02',
        name: 'Amoxicillin 500mg',
        onHand: 10,
        reserved: 5,
        available: 5,
        version: 1,
      },
      {
        medicineId: 'med-ok',
        medicineCode: 'MED-03',
        name: 'Vitamin C',
        onHand: 50,
        reserved: 0,
        available: 50,
        version: 1,
      },
    ],
    total: 25,
  });
  render(
    <MemoryRouter>
      <StockPage api={{ stock, receiveStock } as unknown as PharmacyApi} />
    </MemoryRouter>,
  );

  await screen.findByText('Paracetamol 500mg');
  expect(screen.getByText('Hết hàng')).toBeTruthy();
  expect(screen.getByText('Sắp hết')).toBeTruthy();
  expect(screen.getByText('Còn hàng')).toBeTruthy();
  expect(screen.getByText('Trang 1 / 2')).toBeTruthy();

  const buttons = screen.getAllByRole('button', { name: 'Nhập thêm' });
  fireEvent.click(buttons[0]);
  const panel = screen.getByLabelText('Nhập nhanh tồn kho');
  expect(panel.textContent).toContain('Paracetamol 500mg');

  fireEvent.change(within(panel).getByLabelText('Số lượng nhập'), {
    target: { value: '15' },
  });
  fireEvent.click(within(panel).getByRole('button', { name: 'Nhập tồn' }));
  await waitFor(() =>
    expect(receiveStock).toHaveBeenCalledWith(
      { medicineId: 'med-empty', quantity: 15, batchRef: '' },
      expect.any(String),
    ),
  );
  await screen.findByText(/Đã ghi nhận phiếu nhập #CCCC3333/);
  expect(stock).toHaveBeenCalledTimes(2);
});
