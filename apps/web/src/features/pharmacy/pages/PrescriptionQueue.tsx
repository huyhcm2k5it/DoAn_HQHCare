import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router-dom';
import type {
  HoldState,
  PharmacyApi,
  Prescription,
  PrescriptionDetail as Detail,
  QueueScope,
} from '../types';
import { statusLabel, statusTone } from '../status';
import { ErrorPanel } from '../../../shared/ui/ErrorPanel';
import { Loading } from '../../../shared/ui/Loading';
import { EmptyState } from '../../../shared/ui/EmptyState';
import { PrescriptionDetail } from './PrescriptionDetail';
import { useQueuePatients } from '../hooks/useQueuePatients';
import type { PatientApi } from '../../patient/types';
import { formatBirthDate, sexLabel } from '../../patient/display';
import '../pharmacy.css';
import '../queue-workspace.css';

const pageSize = 20;
const LAST_RX_KEY = 'hqh_pharmacy_last_rx:';
const holdFilterOptions: Array<[HoldState | '', string]> = [
  ['', 'Tất cả trạng thái'],
  ['COMMITTED', 'Sẵn sàng cấp phát'],
  ['NOT_HELD', 'Chưa giữ thuốc'],
  ['HELD', 'Đang giữ thuốc'],
  ['SETTLEMENT_LOCKED', 'Đang xác nhận thanh toán'],
  ['EXPIRED', 'Đã hết hạn giữ'],
  ['RELEASED', 'Đã nhả thuốc'],
];

function formatOrder(page: number, index: number) {
  return String((page - 1) * pageSize + index + 1).padStart(3, '0');
}

export function PrescriptionQueue({
  api,
  patientApi,
  viewerId,
}: {
  api: PharmacyApi;
  patientApi?: PatientApi;
  viewerId?: string;
}) {
  const { prescriptionId } = useParams();
  const detailPanel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (prescriptionId && window.innerWidth <= 900)
      detailPanel.current?.scrollIntoView({ block: 'start' });
  }, [prescriptionId]);
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const rawPage = Number(params.get('queuePage'));
  const page = Number.isSafeInteger(rawPage) && rawPage > 0 ? rawPage : 1;
  const scope: QueueScope =
    params.get('scope') === 'dispensed' ? 'dispensed' : 'pending';
  const rawHoldState = params.get('holdState') ?? '';
  const holdState = (
    scope === 'pending' &&
    holdFilterOptions.some(([code]) => code === rawHoldState)
      ? rawHoldState
      : ''
  ) as HoldState | '';

  const [recentSelection, setRecentSelection] = useState<{
    viewerId: string;
    id: string;
    search: string;
  }>();
  const selectionKey = viewerId ? LAST_RX_KEY + viewerId : undefined;
  const [lookup, setLookup] = useState('');
  const [lookupError, setLookupError] = useState('');
  const [quickFilter, setQuickFilter] = useState('');
  const [selectedDetail, setSelectedDetail] = useState<Detail>();
  const [generation, setGeneration] = useState(0);
  const [silentTick, setSilentTick] = useState(0);
  const [items, setItems] = useState<Prescription[]>();
  const [total, setTotal] = useState(0);
  const [updatedAt, setUpdatedAt] = useState<Date>();
  const [error, setError] = useState<unknown>();
  const completedId = useRef('');
  const queryKey = `${scope}:${holdState}:${page}:${generation}`;
  const lastKey = useRef(queryKey);

  const onChanged = useCallback(
    (data: Detail) => {
      setSelectedDetail(data);
      if (
        data.latestHoldState === 'DISPENSED' &&
        completedId.current !== data.prescriptionId
      ) {
        completedId.current = data.prescriptionId;
        try {
          if (selectionKey) window.sessionStorage.removeItem(selectionKey);
          setRecentSelection(undefined);
        } catch {
          // Ignore storage restrictions.
        }
        setGeneration((x) => x + 1);
      } else if (data.latestHoldState) {
        setItems((prev) =>
          prev?.map((item) =>
            (item.prescriptionId ?? item.id) === data.prescriptionId
              ? { ...item, latestHoldState: data.latestHoldState }
              : item,
          ),
        );
      }
    },
    [selectionKey],
  );

  // Restore only after an explicit click, scoped to the currently signed-in user.
  useEffect(() => {
    setRecentSelection(undefined);
    if (!selectionKey || !viewerId) return;
    try {
      if (prescriptionId) {
        window.sessionStorage.setItem(
          selectionKey,
          JSON.stringify({ id: prescriptionId, search: params.toString() }),
        );
      } else {
        const raw = window.sessionStorage.getItem(selectionKey);
        if (!raw) return;
        const saved = JSON.parse(raw) as { id?: unknown; search?: unknown };
        if (
          typeof saved.id === 'string' &&
          /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(saved.id)
        ) {
          setRecentSelection({
            viewerId,
            id: saved.id,
            search: typeof saved.search === 'string' ? saved.search : '',
          });
        }
      }
    } catch {
      // Browsing and manual lookup remain available when storage is restricted.
    }
  }, [prescriptionId, params, selectionKey, viewerId]);

  useEffect(() => {
    const controller = new AbortController();
    const isHardReload = lastKey.current !== queryKey;
    lastKey.current = queryKey;
    if (isHardReload || !items) {
      setItems(undefined);
      setError(undefined);
    }
    const call =
      scope === 'pending' && !holdState
        ? api.queue(page, controller.signal)
        : api.queue(page, controller.signal, { scope, holdState });
    call.then(
      (result) => {
        if (!controller.signal.aborted) {
          const last = Math.max(1, Math.ceil(result.total / pageSize));
          if (page > last) {
            setParams(
              (current) => {
                const next = new URLSearchParams(current);
                next.set('queuePage', String(last));
                return next;
              },
              { replace: true },
            );
            return;
          }
          setItems(result.items);
          setTotal(result.total);
          setUpdatedAt(new Date());
          setError(undefined);
        }
      },
      (caught) => {
        if (!controller.signal.aborted && (isHardReload || !items))
          setError(caught);
      },
    );
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, page, scope, holdState, generation, silentTick, setParams]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') setSilentTick((x) => x + 1);
    }, 15000);
    return () => window.clearInterval(timer);
  }, []);

  const visibleDetail =
    selectedDetail?.prescriptionId === prescriptionId
      ? selectedDetail
      : undefined;
  const { list, patients } = useQueuePatients(items, patientApi);

  const displayedItems = useMemo(() => {
    if (!items) return undefined;
    const needle = quickFilter.trim().toLowerCase();
    if (!needle) return items;
    return items.filter((rx) => {
      const id = (rx.prescriptionId ?? rx.id).toLowerCase();
      const short = id.slice(0, 8);
      const patient = patients.get(rx.patientId);
      const fullName = patient?.fullName?.toLowerCase() ?? '';
      return (
        id.includes(needle) ||
        short.includes(needle.replace(/^#/, '')) ||
        fullName.includes(needle)
      );
    });
  }, [items, patients, quickFilter]);

  function updateQueueParams(changes: Record<string, string | null>) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      Object.entries(changes).forEach(([k, v]) =>
        v ? next.set(k, v) : next.delete(k),
      );
      return next;
    });
  }

  function changePage(nextPage: number) {
    updateQueueParams({ queuePage: String(nextPage) });
  }

  const queueQuery = useMemo(() => {
    const next = new URLSearchParams();
    if (page > 1) next.set('queuePage', String(page));
    if (scope === 'dispensed') next.set('scope', 'dispensed');
    if (holdState) next.set('holdState', holdState);
    const s = next.toString();
    return s ? '?' + s : '';
  }, [page, scope, holdState]);

  const emptyMessage = quickFilter.trim()
    ? 'Không có toa khớp từ khóa lọc trên trang này'
    : scope === 'dispensed'
      ? 'Chưa có toa đã cấp phát'
      : holdState
        ? 'Không có toa nào ở trạng thái đã chọn'
        : 'Không có toa chờ cấp';

  return (
    <section
      className={
        'page-content pharmacy quan-workflow dispensing-page' +
        (prescriptionId ? ' has-selection' : '')
      }
    >
      <header className="page-heading">
        <div>
          <p className="eyebrow">QUẦY DƯỢC</p>
          <h1>Cấp phát thuốc</h1>
          <p>
            Chọn toa, đối chiếu người bệnh, kiểm tra thanh toán rồi bàn giao
            thuốc.
          </p>
        </div>
        <Link className="button button-secondary" to="/staff/pharmacy/stock">
          Kho thuốc
        </Link>
      </header>
      {!prescriptionId &&
        recentSelection?.viewerId === viewerId &&
        recentSelection && (
          <p className="field-hint">
            <Link
              to={
                '/staff/pharmacy/prescriptions/' +
                encodeURIComponent(recentSelection.id) +
                (recentSelection.search ? '?' + recentSelection.search : '')
              }
            >
              Mở lại toa vừa xem
            </Link>
          </p>
        )}
      <form
        className="rx-lookup state-card"
        onSubmit={(e) => {
          e.preventDefault();
          const id = lookup.trim().toLowerCase();
          if (
            !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
              id,
            )
          ) {
            setLookupError('Nhập đầy đủ mã toa trên phiếu, gồm 36 ký tự.');
            return;
          }
          setLookupError('');
          navigate(
            '/staff/pharmacy/prescriptions/' +
              encodeURIComponent(id) +
              queueQuery +
              '#prescription-detail',
          );
        }}
      >
        <label htmlFor="rx-lookup">
          Tra cứu mã toa
          <input
            id="rx-lookup"
            value={lookup}
            onChange={(e) => {
              setLookup(e.target.value);
              setLookupError('');
            }}
            placeholder="Dán mã toa đầy đủ trên phiếu"
            aria-describedby="rx-lookup-hint"
            aria-invalid={Boolean(lookupError)}
            required
          />
        </label>
        <button className="button button-primary" type="submit">
          Mở toa
        </button>
        <p id="rx-lookup-hint" className="field-hint">
          Tra cứu cả toa đang chờ và toa đã cấp theo mã đầy đủ. Có thể chuyển
          nhanh giữa danh sách chờ cấp và đã cấp bên dưới.
        </p>
        {lookupError && <p role="alert">{lookupError}</p>}
      </form>
      <div className="pharmacy-workspace dispensing-workspace">
        <aside
          className="state-card prescription-sidebar"
          aria-label="Hàng chờ cấp phát"
        >
          <div className="rx-queue-heading">
            <div>
              <h2>
                {scope === 'dispensed' ? 'Toa đã cấp phát' : 'Toa chờ cấp'}
              </h2>
              <p className="field-hint">
                {items
                  ? `${total} toa · ${
                      scope === 'dispensed'
                        ? 'Cấp gần nhất ở trên'
                        : 'Toa ký trước ở trên'
                    }${
                      updatedAt
                        ? ' · ' +
                          updatedAt.toLocaleTimeString('vi-VN', {
                            hour: '2-digit',
                            minute: '2-digit',
                            second: '2-digit',
                          })
                        : ''
                    }`
                  : 'Đang cập nhật hàng chờ'}
              </p>
            </div>
            <button
              className="button button-secondary"
              onClick={() => setGeneration((x) => x + 1)}
              disabled={!items && !error}
            >
              Làm mới
            </button>
          </div>

          <div
            className="rx-scope-tabs"
            role="tablist"
            aria-label="Phạm vi danh sách toa"
          >
            <button
              type="button"
              role="tab"
              aria-selected={scope === 'pending'}
              className={
                'button ' +
                (scope === 'pending' ? 'button-primary' : 'button-secondary')
              }
              onClick={() => {
                if (scope === 'pending') return;
                setQuickFilter('');
                updateQueueParams({
                  scope: null,
                  holdState: null,
                  queuePage: '1',
                });
              }}
            >
              Chờ cấp phát
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={scope === 'dispensed'}
              className={
                'button ' +
                (scope === 'dispensed' ? 'button-primary' : 'button-secondary')
              }
              onClick={() => {
                if (scope === 'dispensed') return;
                setQuickFilter('');
                updateQueueParams({
                  scope: 'dispensed',
                  holdState: null,
                  queuePage: '1',
                });
              }}
            >
              Đã cấp phát
            </button>
          </div>

          <div className="rx-queue-filters">
            {scope === 'pending' && (
              <label htmlFor="rx-hold-filter">
                Trạng thái giữ thuốc
                <select
                  id="rx-hold-filter"
                  value={holdState}
                  onChange={(e) =>
                    updateQueueParams({
                      holdState: e.target.value || null,
                      queuePage: '1',
                    })
                  }
                >
                  {holdFilterOptions.map(([value, label]) => (
                    <option key={value || 'ALL'} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label htmlFor="rx-quick-filter">
              Lọc nhanh trên trang
              <input
                id="rx-quick-filter"
                type="search"
                value={quickFilter}
                onChange={(e) => setQuickFilter(e.target.value)}
                placeholder="Tên người bệnh hoặc 8 ký tự mã toa"
              />
            </label>
          </div>

          <div
            ref={list}
            className="rx-queue-list"
            tabIndex={0}
            aria-label="Danh sách toa chờ cấp"
            aria-busy={!items && !error}
          >
            {error ? (
              <ErrorPanel
                error={error}
                onRetry={() => setGeneration((x) => x + 1)}
              />
            ) : !displayedItems ? (
              <Loading label="Đang tải hàng chờ" />
            ) : !displayedItems.length ? (
              <EmptyState title={emptyMessage} />
            ) : (
              displayedItems.map((rx, index) => {
                const id = rx.prescriptionId ?? rx.id;
                const patient = patients.get(rx.patientId);
                const state = rx.latestHoldState;
                return (
                  <Link
                    key={id}
                    aria-current={prescriptionId === id ? 'page' : undefined}
                    data-patient-id={rx.patientId}
                    className="prescription-option"
                    to={
                      '/staff/pharmacy/prescriptions/' +
                      encodeURIComponent(id) +
                      queueQuery +
                      '#prescription-detail'
                    }
                  >
                    <div className="rx-option-head">
                      <span className="rx-order-badge">
                        {formatOrder(page, index)}
                      </span>
                      <small title={id}>
                        Toa #{id.slice(0, 8).toUpperCase()}
                      </small>
                      {state && (
                        <span
                          className="status-pill rx-option-status"
                          data-tone={statusTone(state)}
                        >
                          {statusLabel[state]}
                        </span>
                      )}
                    </div>
                    <strong>
                      {patient?.fullName ??
                        'Hồ sơ #' + rx.patientId.slice(0, 8).toUpperCase()}
                    </strong>
                    <span>
                      {patient ? (
                        <>
                          {sexLabel(patient.sex)} ·{' '}
                          {formatBirthDate(patient.birthDate)}
                        </>
                      ) : (
                        'Chưa có thông tin đối chiếu'
                      )}
                    </span>
                    <span>
                      {rx.itemsSnapshot.length} loại thuốc · Phiên bản{' '}
                      {rx.revision}
                      {rx.dispensedAt
                        ? ' · Cấp ' +
                          new Date(rx.dispensedAt).toLocaleString('vi-VN', {
                            hour: '2-digit',
                            minute: '2-digit',
                            day: '2-digit',
                            month: '2-digit',
                          })
                        : ''}
                    </span>
                  </Link>
                );
              })
            )}
          </div>
          <nav className="rx-pagination" aria-label="Phân trang toa thuốc">
            <span>
              {items?.length
                ? `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)} / ${total}`
                : '—'}
            </span>
            <div>
              <button
                className="button button-secondary"
                disabled={page === 1 || !items}
                onClick={() => changePage(page - 1)}
                aria-label="Trang toa trước"
              >
                ←
              </button>
              <span>
                Trang {page}/{Math.max(1, Math.ceil(total / pageSize))}
              </span>
              <button
                className="button button-secondary"
                disabled={!items || page * pageSize >= total}
                onClick={() => changePage(page + 1)}
                aria-label="Trang toa sau"
              >
                →
              </button>
            </div>
          </nav>
          {total > pageSize && (
            <form
              className="rx-page-jump"
              key={page}
              onSubmit={(e) => {
                e.preventDefault();
                const value = Number(new FormData(e.currentTarget).get('page'));
                if (
                  Number.isInteger(value) &&
                  value >= 1 &&
                  value <= Math.ceil(total / pageSize)
                )
                  changePage(value);
              }}
            >
              <label>
                Đến trang
                <input
                  name="page"
                  type="number"
                  min={1}
                  max={Math.ceil(total / pageSize)}
                  defaultValue={page}
                  required
                />
              </label>
              <button className="button button-secondary" disabled={!items}>
                Đi
              </button>
            </form>
          )}
        </aside>
        <div
          className="state-card prescription-main"
          id="prescription-detail"
          ref={detailPanel}
        >
          {prescriptionId ? (
            <>
              <div className="rx-selection-note">
                <span>
                  {visibleDetail?.latestHoldState === 'DISPENSED'
                    ? 'Toa đã cấp · Chỉ đọc'
                    : 'Toa đang đối chiếu'}
                </span>
                <Link to={'/staff/pharmacy' + queueQuery}>← Hàng chờ</Link>
              </div>
              <PrescriptionDetail
                key={prescriptionId}
                api={api}
                patientApi={patientApi}
                onChanged={onChanged}
                prescriptionId={prescriptionId}
              />
            </>
          ) : (
            <div className="rx-empty-selection">
              <EmptyState title="Chọn toa cần cấp phát" />
              <p>
                Chọn người bệnh trong hàng chờ hoặc nhập mã toa trên phiếu. Kiểm
                tra họ tên và ngày sinh trước khi giữ thuốc.
              </p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
