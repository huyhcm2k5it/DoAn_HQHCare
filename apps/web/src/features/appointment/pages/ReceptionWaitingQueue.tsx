import { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { AppointmentApi, AppointmentSummary, QueueTicket } from '../types';
import type { CatalogApi } from '../../catalog/types';
import type { PatientApi, PatientProfile } from '../../patient/types';
import { getFullPatientProfile } from '../../patient/api';
import { useAppointmentCatalog } from '../useAppointmentCatalog';
import { AppointmentIdentity } from '../AppointmentIdentity';
import { formatAppointmentTime, queueTone } from '../display';
import { ErrorPanel } from '../../../shared/ui/ErrorPanel';
import { Loading } from '../../../shared/ui/Loading';
import { EmptyState } from '../../../shared/ui/EmptyState';

const pageSize = 20;
const stateLabels: Record<string, string> = {
  WAITING: 'Đang chờ',
  CALLED: 'Đã gọi',
  CLAIMED: 'Đang khám',
  IN_SERVICE: 'Đang khám',
  IN_PROGRESS: 'Đang khám',
  DONE: 'Đã hoàn thành',
  COMPLETED: 'Đã hoàn thành',
  NO_SHOW: 'Vắng mặt',
  CANCELLED: 'Đã hủy',
};

function formatQueueOrder(page: number, index: number) {
  return String((page - 1) * pageSize + index + 1).padStart(3, '0');
}

export function ReceptionWaitingQueue({
  api,
  catalog,
  patientApi,
  dispatch = true,
}: {
  api: AppointmentApi;
  catalog?: CatalogApi;
  patientApi?: PatientApi;
  dispatch?: boolean;
}) {
  const [params, setParams] = useSearchParams();
  const doctorId = params.get('doctorId') ?? '';
  const ticketType = params.get('ticketType') === 'RETURN' ? 'RETURN' : 'FIRST';
  const rawPage = Number(params.get('queuePage'));
  const page = Number.isSafeInteger(rawPage) && rawPage > 0 ? rawPage : 1;
  const labels = useAppointmentCatalog(catalog);
  const [revision, setRevision] = useState(0);
  const [data, setData] = useState<{
    key: string;
    items: QueueTicket[];
    total: number;
    at: Date;
  }>();
  const [loading, setLoading] = useState(true),
    [error, setError] = useState<unknown>();
  const [actionError, setActionError] = useState<unknown>(),
    [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false),
    [selected, setSelected] = useState<QueueTicket>();
  const [appointment, setAppointment] = useState<{
    id: string;
    data?: AppointmentSummary;
    error?: unknown;
  }>();
  const [confirmAbsent, setConfirmAbsent] = useState<QueueTicket>();
  const [handoff, setHandoff] = useState('');
  const [patientNames, setPatientNames] = useState<
    Record<string, PatientProfile>
  >({});
  const fetchedPatientsRef = useRef<Set<string>>(new Set());
  const lock = useRef(false);
  const callIntent = useRef<{ signature: string; key: string } | undefined>(
    undefined,
  );
  const absentIntent = useRef<{ signature: string; key: string } | undefined>(
    undefined,
  );
  const key = [doctorId, ticketType, page].join(':');
  const current = data?.key === key ? data : undefined;

  function filter(values: Record<string, string>) {
    if (lock.current) return;
    setSelected(undefined);
    setConfirmAbsent(undefined);
    setNotice('');
    setActionError(undefined);
    setHandoff('');
    setParams((previous) => {
      const next = new URLSearchParams(previous);
      Object.entries({ ...values, queuePage: '1' }).forEach(([k, v]) =>
        v ? next.set(k, v) : next.delete(k),
      );
      return next;
    });
  }

  function changePage(value: number) {
    setParams((previous) => {
      const next = new URLSearchParams(previous);
      next.set('queuePage', String(value));
      return next;
    });
  }

  useEffect(() => {
    const c = new AbortController();
    setLoading(true);
    setError(undefined);
    if (!api.listQueue) {
      setError(new Error('Chưa có dịch vụ hàng chờ.'));
      setLoading(false);
      return;
    }
    api
      .listQueue(
        { doctorId: doctorId || undefined, ticketType, page, limit: pageSize },
        c.signal,
      )
      .then(
        (result) => {
          if (c.signal.aborted) return;
          const last = Math.max(1, Math.ceil(result.total / pageSize));
          if (page > last) {
            setParams(
              (previous) => {
                const next = new URLSearchParams(previous);
                next.set('queuePage', String(last));
                return next;
              },
              { replace: true },
            );
            return;
          }
          setData({ key, ...result, at: new Date() });
        },
        (caught) => {
          if (!c.signal.aborted) setError(caught);
        },
      )
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => c.abort();
  }, [api, doctorId, ticketType, page, key, revision, setParams]);

  // Resolve patient names for visible queue tickets (cached locally)
  const queuePatientIds = useMemo(() => {
    const ids = new Set<string>();
    for (const item of current?.items ?? []) {
      if (item.patientId && !fetchedPatientsRef.current.has(item.patientId))
        ids.add(item.patientId);
    }
    return [...ids];
  }, [current]);

  useEffect(() => {
    if (!patientApi || !queuePatientIds.length) return;
    const controller = new AbortController();
    queuePatientIds.forEach((id) => fetchedPatientsRef.current.add(id));
    Promise.allSettled(
      queuePatientIds.map(async (id) => {
        const profile = await getFullPatientProfile(
          patientApi,
          id,
          controller.signal,
        );
        return [id, profile] as const;
      }),
    ).then((results) => {
      if (controller.signal.aborted) {
        queuePatientIds.forEach((id) => fetchedPatientsRef.current.delete(id));
        return;
      }
      const next: Record<string, PatientProfile> = {};
      results.forEach((outcome, index) => {
        const id = queuePatientIds[index];
        if (outcome.status === 'fulfilled') next[id] = outcome.value[1];
        else fetchedPatientsRef.current.delete(id);
      });
      if (Object.keys(next).length)
        setPatientNames((prev) => ({ ...prev, ...next }));
    });
    return () => controller.abort();
  }, [patientApi, queuePatientIds]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      if (
        document.visibilityState === 'visible' &&
        !lock.current &&
        !confirmAbsent
      )
        setRevision((x) => x + 1);
    }, 15000);
    return () => window.clearInterval(timer);
  }, [confirmAbsent]);

  const selectedId = selected?.appointmentId;
  useEffect(() => {
    if (!selectedId) return;
    const c = new AbortController();
    setAppointment({ id: selectedId });
    api.getAppointment(selectedId, c.signal).then(
      (result) => {
        if (!c.signal.aborted) setAppointment({ id: selectedId, data: result });
      },
      (caught) => {
        if (!c.signal.aborted)
          setAppointment({ id: selectedId, error: caught });
      },
    );
    return () => c.abort();
  }, [api, selectedId, revision]);

  const active = current?.items.find((x) => x.ticketId === selected?.ticketId);
  const activeAppointment =
    appointment?.id === selectedId ? appointment : undefined;
  const chosenDoctor = labels.doctors.find((x) => x.id === doctorId);

  const pageCounts = useMemo(() => {
    let waiting = 0;
    let called = 0;
    let inService = 0;
    for (const item of current?.items ?? []) {
      if (item.state === 'WAITING') waiting += 1;
      else if (item.state === 'CALLED') called += 1;
      else if (['CLAIMED', 'IN_SERVICE', 'IN_PROGRESS'].includes(item.state))
        inService += 1;
    }
    return { waiting, called, inService };
  }, [current]);

  async function callNext() {
    if (
      lock.current ||
      !api.callNext ||
      !doctorId ||
      !current?.total ||
      loading ||
      error
    )
      return;
    lock.current = true;
    setBusy(true);
    setActionError(undefined);
    setNotice('');
    const signature = JSON.stringify({ doctorId, ticketType });
    if (callIntent.current?.signature !== signature)
      callIntent.current = { signature, key: crypto.randomUUID() };
    try {
      const ticket = await api.callNext(
        { doctorId, ticketType },
        callIntent.current.key,
      );
      callIntent.current = undefined;
      setSelected(ticket);
      setHandoff('');
      setNotice('Đã gọi phiếu #' + ticket.ticketId.slice(0, 8).toUpperCase());
      setRevision((x) => x + 1);
    } catch (caught) {
      const empty = (caught as { code?: string }).code === 'QUEUE_EMPTY';
      if (empty) {
        setSelected(undefined);
        setHandoff('');
        setNotice('Chưa có lượt đang chờ để gọi. Hàng chờ đang trống.');
      } else {
        setActionError(caught);
      }
      if ((caught as { status?: number }).status === 409) {
        callIntent.current = undefined;
        setRevision((x) => x + 1);
      }
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function markAbsent() {
    if (!confirmAbsent || lock.current || !api.noShow || loading || error)
      return;
    const target = current?.items.find(
      (x) => x.ticketId === confirmAbsent.ticketId,
    );
    if (
      !target ||
      target.state !== 'CALLED' ||
      target.version !== confirmAbsent.version
    ) {
      setConfirmAbsent(undefined);
      setActionError(
        new Error(
          'Lượt khám đã thay đổi. Làm mới hàng chờ trước khi thao tác.',
        ),
      );
      return;
    }
    lock.current = true;
    setBusy(true);
    setActionError(undefined);
    const signature = JSON.stringify([target.ticketId, target.version]);
    if (absentIntent.current?.signature !== signature)
      absentIntent.current = { signature, key: crypto.randomUUID() };
    try {
      await api.noShow(
        target.ticketId,
        { reasonCode: 'PATIENT_ABSENT', expectedVersion: target.version },
        absentIntent.current.key,
      );
      absentIntent.current = undefined;
      setConfirmAbsent(undefined);
      setSelected(undefined);
      setNotice('Đã ghi nhận người bệnh vắng mặt.');
      setRevision((x) => x + 1);
    } catch (caught) {
      setActionError(caught);
      if ((caught as { status?: number }).status === 409) {
        setConfirmAbsent(undefined);
        absentIntent.current = undefined;
        setRevision((x) => x + 1);
      }
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  return (
    <section
      className="reception-queue-workspace"
      aria-label="Quản lý hàng chờ"
    >
      <header className="page-heading">
        <div>
          <h2>Quản lý hàng chờ</h2>
          <p>
            Theo dõi thứ tự chờ, gọi số tiếp theo và ghi nhận vắng mặt ngay trên
            một màn hình.
          </p>
        </div>
        <button
          className="button button-secondary"
          onClick={() => setRevision((x) => x + 1)}
          disabled={busy || loading}
        >
          Làm mới hàng chờ
        </button>
      </header>

      <div className="state-card queue-filters">
        <label htmlFor="queue-doctor">
          Bác sĩ phụ trách
          <select
            id="queue-doctor"
            value={doctorId}
            disabled={busy || Boolean(confirmAbsent)}
            onChange={(e) => filter({ doctorId: e.target.value })}
          >
            <option value="">Tất cả bác sĩ</option>
            {labels.doctors
              .filter((x) => x.status === 'ACTIVE')
              .map((x) => (
                <option key={x.id} value={x.id}>
                  {x.displayName}
                  {labels.departments.find((d) => d.id === x.departmentId)?.name
                    ? ' · ' +
                      labels.departments.find((d) => d.id === x.departmentId)!
                        .name
                    : ''}
                </option>
              ))}
          </select>
        </label>
        <label htmlFor="queue-type">
          Loại lượt khám
          <select
            id="queue-type"
            value={ticketType}
            disabled={busy || Boolean(confirmAbsent)}
            onChange={(e) => filter({ ticketType: e.target.value })}
          >
            <option value="FIRST">Khám lần đầu</option>
            <option value="RETURN">Quay lại sau xét nghiệm</option>
          </select>
        </label>
        {dispatch && (
          <button
            className="button button-primary"
            disabled={
              busy ||
              loading ||
              Boolean(error) ||
              !doctorId ||
              !current?.total ||
              Boolean(confirmAbsent)
            }
            onClick={callNext}
          >
            {busy ? 'Đang xử lý…' : 'Gọi số tiếp'}
          </button>
        )}
      </div>

      {dispatch && !doctorId && (
        <p className="field-hint">
          Chọn bác sĩ để gọi lượt của đúng phòng khám.
        </p>
      )}
      {labels.error != null && <ErrorPanel error={labels.error} />}
      <div className="queue-status-strip">
        <p className="field-hint" role="status">
          {current
            ? `${current.total} lượt · Cập nhật ${current.at.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}`
            : 'Đang tải hàng chờ'}{' '}
          · Tự cập nhật mỗi 15 giây khi mở màn hình này.
        </p>
        {current && current.items.length > 0 && (
          <div
            className="queue-counters"
            aria-label="Phân bổ trên trang hiện tại"
          >
            <span className="status-pill" data-tone="warning">
              Đang chờ: {pageCounts.waiting}
            </span>
            <span className="status-pill" data-tone="success">
              Đã gọi: {pageCounts.called}
            </span>
            <span className="status-pill" data-tone="info">
              Đang khám: {pageCounts.inService}
            </span>
          </div>
        )}
      </div>

      {error != null && (
        <ErrorPanel error={error} onRetry={() => setRevision((x) => x + 1)} />
      )}
      {actionError != null && <ErrorPanel error={actionError} />}
      {notice && (
        <p className="state-card" role="status">
          {notice}
        </p>
      )}

      <div className="queue-columns">
        <section className="state-card queue-list-panel">
          <h3>
            {chosenDoctor?.displayName ?? 'Tất cả bác sĩ'} ·{' '}
            {ticketType === 'RETURN'
              ? 'Quay lại sau xét nghiệm'
              : 'Khám lần đầu'}
          </h3>
          <div
            className="queue-scroll"
            tabIndex={0}
            aria-label="Danh sách lượt khám"
            aria-busy={loading}
          >
            {!current && loading ? (
              <Loading label="Đang tải hàng chờ" />
            ) : current?.items.length ? (
              current.items.map((ticket, index) => {
                const person = ticket.patientId
                  ? patientNames[ticket.patientId]
                  : undefined;
                const order = formatQueueOrder(page, index);
                return (
                  <button
                    key={ticket.ticketId}
                    className={
                      'queue-ticket-option' +
                      (selected?.ticketId === ticket.ticketId
                        ? ' is-selected'
                        : '')
                    }
                    aria-pressed={selected?.ticketId === ticket.ticketId}
                    onClick={() => {
                      setSelected(ticket);
                      setConfirmAbsent(undefined);
                      setActionError(undefined);
                      setHandoff('');
                    }}
                  >
                    <div className="queue-ticket-head">
                      <span className="queue-order-badge">{order}</span>
                      <strong>
                        {person?.fullName
                          ? `${person.fullName} · Phiếu #${ticket.ticketId.slice(0, 8).toUpperCase()}`
                          : `Phiếu #${ticket.ticketId.slice(0, 8).toUpperCase()}`}
                      </strong>
                    </div>
                    <div className="queue-ticket-badges">
                      <span
                        className="status-pill"
                        data-tone={queueTone(ticket.state)}
                      >
                        {stateLabels[ticket.state] ??
                          'Chưa xác nhận trạng thái'}
                      </span>
                      {ticket.ticketType === 'RETURN' && (
                        <span className="status-pill" data-tone="info">
                          Quay lại
                        </span>
                      )}
                    </div>
                    <small>
                      {labels.doctors.find((x) => x.id === ticket.doctorId)
                        ?.displayName ?? 'Chưa có tên bác sĩ'}{' '}
                      · {ticket.room ? 'Phòng ' + ticket.room : 'Chưa có phòng'}
                    </small>
                  </button>
                );
              })
            ) : (
              !error && <EmptyState title="Hàng chờ đang trống" />
            )}
          </div>
          <nav
            className="queue-pagination"
            aria-label="Phân trang hàng chờ tiếp nhận"
          >
            <span>
              {current?.total
                ? `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, current.total)} / ${current.total}`
                : '0 lượt'}
            </span>
            <div>
              <button
                className="button button-secondary"
                disabled={
                  page <= 1 || busy || loading || Boolean(confirmAbsent)
                }
                onClick={() => changePage(page - 1)}
              >
                Trước
              </button>
              <span>
                Trang {page}/
                {Math.max(1, Math.ceil((current?.total ?? 0) / pageSize))}
              </span>
              <button
                className="button button-secondary"
                disabled={
                  !current ||
                  page * pageSize >= current.total ||
                  busy ||
                  loading ||
                  Boolean(confirmAbsent)
                }
                onClick={() => changePage(page + 1)}
              >
                Sau
              </button>
            </div>
          </nav>
        </section>

        <section
          className="queue-selected"
          aria-label="Lượt khám đang đối chiếu"
        >
          {!selected ? (
            <EmptyState
              title="Chọn một lượt để đối chiếu"
              description="Kiểm tra họ tên, ngày sinh và phòng khám trước khi gọi số hoặc đánh dấu vắng mặt."
            />
          ) : (
            <>
              <div className="state-card">
                <div className="queue-selected-header">
                  <h3>Phiếu #{selected.ticketId.slice(0, 8).toUpperCase()}</h3>
                  <span
                    className="status-pill"
                    data-tone={queueTone(active?.state ?? selected.state)}
                  >
                    {stateLabels[active?.state ?? selected.state] ??
                      'Chưa xác nhận trạng thái'}
                  </span>
                </div>
                {activeAppointment?.error ? (
                  <ErrorPanel
                    error={activeAppointment.error}
                    onRetry={() => setRevision((x) => x + 1)}
                  />
                ) : !activeAppointment?.data ? (
                  <Loading label="Đang tải thông tin người khám" />
                ) : (
                  <p>
                    Giờ hẹn:{' '}
                    {formatAppointmentTime(
                      activeAppointment.data.appointment?.startAt,
                    )}
                  </p>
                )}
              </div>
              {activeAppointment?.data && (
                <AppointmentIdentity
                  appointment={activeAppointment.data.appointment}
                  labels={labels}
                  patientApi={patientApi}
                />
              )}
              {dispatch && active?.state === 'CALLED' && (
                <div className="state-card">
                  <h3>Thao tác với lượt đã gọi</h3>
                  <div className="quan-actions">
                    <button
                      className="button button-secondary"
                      disabled={busy || loading || Boolean(error)}
                      onClick={() => {
                        setConfirmAbsent(active);
                        setActionError(undefined);
                      }}
                    >
                      Đánh dấu vắng
                    </button>
                    {active.doctorId && (
                      <button
                        className="button button-secondary"
                        disabled={busy}
                        onClick={async () => {
                          const url = new URL(
                            '/doctor/clinical',
                            window.location.origin,
                          );
                          url.search = new URLSearchParams({
                            ticketId: active.ticketId,
                            doctorId: active.doctorId!,
                            ticketVersion: String(active.version),
                          }).toString();
                          try {
                            await navigator.clipboard.writeText(url.toString());
                            setHandoff('Đã sao chép liên kết bàn khám.');
                          } catch {
                            setHandoff(url.toString());
                          }
                        }}
                      >
                        Sao chép liên kết bàn khám
                      </button>
                    )}
                  </div>
                  {handoff && (
                    <p role="status" className="queue-code">
                      {handoff}
                    </p>
                  )}
                </div>
              )}
              {confirmAbsent && (
                <section
                  className="state-card queue-confirm"
                  aria-label="Xác nhận người bệnh vắng"
                >
                  <h3>Xác nhận người bệnh vắng mặt?</h3>
                  <p>
                    Phiếu #{confirmAbsent.ticketId.slice(0, 8).toUpperCase()} ·{' '}
                    {labels.doctors.find((x) => x.id === confirmAbsent.doctorId)
                      ?.displayName ?? 'Bác sĩ phụ trách'}
                    . Chỉ xác nhận sau khi đã gọi và kiểm tra người bệnh chưa có
                    mặt.
                  </p>
                  <div className="quan-actions">
                    <button
                      className="button button-secondary"
                      disabled={busy}
                      onClick={() => setConfirmAbsent(undefined)}
                    >
                      Quay lại
                    </button>
                    <button
                      className="button quan-danger"
                      disabled={busy || loading || Boolean(error)}
                      onClick={markAbsent}
                    >
                      Xác nhận vắng mặt
                    </button>
                  </div>
                </section>
              )}
            </>
          )}
        </section>
      </div>
    </section>
  );
}
