import { useSearchParams } from 'react-router-dom';
import { getFullPatientProfile } from '../../patient/api';
import type { PatientApi, PatientProfile } from '../../patient/types';
import type { CatalogApi } from '../../catalog/types';
import {
  appointmentLabels,
  appointmentTone,
  chargeLabels,
  chargeTone,
  formatAppointmentClock,
  formatAppointmentTime,
  shortAppointmentId,
} from '../display';
import { useAppointmentCatalog } from '../useAppointmentCatalog';
import { AvailableSlots } from './AvailableSlots';
import { useEffect, useMemo, useRef, useState } from 'react';
import type {
  AppointmentApi,
  AppointmentSummary,
  QueueTicket,
  ReceptionAppointmentsResult,
} from '../types';
import { ErrorPanel } from '../../../shared/ui/ErrorPanel';
import { Loading } from '../../../shared/ui/Loading';
import { formatBirthDate, sexLabel } from '../../patient/display';
import {
  Search,
  CalendarDays,
  CheckCircle2,
  ClipboardList,
  Users,
  RefreshCw,
  X,
} from 'lucide-react';
import './reception.css';
import { ReceptionWaitingQueue } from './ReceptionWaitingQueue';

const dailyPageSize = 20;
const stateOptions: Array<[string, string]> = [
  ['', 'Tất cả trạng thái'],
  ['CONFIRMED', 'Đã xác nhận'],
  ['PENDING_PAYMENT', 'Chờ thanh toán'],
  ['SETTLEMENT_LOCKED', 'Đang xác nhận thanh toán'],
  ['CHECKED_IN', 'Đã tiếp nhận'],
  ['IN_SERVICE', 'Đang khám'],
  ['COMPLETED', 'Đã hoàn thành'],
  ['NO_SHOW', 'Vắng mặt'],
  ['CANCELLED', 'Đã hủy'],
  ['EXPIRED', 'Đã hết hạn'],
];

function vietnamToday() {
  return new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(new Date());
}

function dayVN(value: Date) {
  return new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(value);
}

function isSameVietnamDay(startAt: unknown, targetDay: string) {
  if (typeof startAt !== 'string') return false;
  const parsed = new Date(startAt);
  return Number.isFinite(parsed.getTime()) && dayVN(parsed) === targetDay;
}

function isCheckInReady(item: AppointmentSummary, today: string) {
  return (
    item.state === 'CONFIRMED' &&
    item.chargeStatus === 'PAID' &&
    isSameVietnamDay(item.appointment?.startAt, today)
  );
}

export function ReceptionQueue({
  api,
  patientApi,
  catalog,
}: {
  api: AppointmentApi;
  patientApi?: PatientApi;
  catalog?: CatalogApi;
}) {
  const [params, setParams] = useSearchParams();
  const rawTab = params.get('tab') ?? 'r01';
  const activeTab =
    rawTab === 'r02'
      ? 'r02'
      : rawTab === 'r04' || rawTab === 'r05'
        ? 'r05'
        : 'r01';
  const desk = activeTab === 'r01';
  const queueVisible = activeTab === 'r05';
  const today = vietnamToday();
  const labels = useAppointmentCatalog(catalog);

  const input = useRef<HTMLInputElement>(null);
  const [lookup, setLookup] = useState('');
  const [profileQuery, setProfileQuery] = useState('');
  const [profilePage, setProfilePage] = useState(1);
  const [profileTotal, setProfileTotal] = useState(0);
  const [profileRevision, setProfileRevision] = useState(0);
  const [profileLoading, setProfileLoading] = useState(false);
  const lookupRequest = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => lookupRequest.current?.abort(), []);

  const [profiles, setProfiles] = useState<PatientProfile[]>();
  const [selected, setSelected] = useState<PatientProfile>();
  const [appointments, setAppointments] = useState<AppointmentSummary[]>();
  const [listPatientId, setListPatientId] = useState<string>();
  const [listPage, setListPage] = useState(1);
  const [listScope, setListScope] = useState<'today' | 'all'>('today');
  const [listTotal, setListTotal] = useState(0);
  const [listLoading, setListLoading] = useState(false);
  const [listError, setListError] = useState<unknown>();
  const [listRevision, setListRevision] = useState(0);

  // Daily desk table state (AP-021)
  const [dailyDate, setDailyDate] = useState(today);
  const [dailyDoctorId, setDailyDoctorId] = useState('');
  const [dailyState, setDailyState] = useState('');
  const [dailyPage, setDailyPage] = useState(1);
  const [dailyRevision, setDailyRevision] = useState(0);
  const [dailyData, setDailyData] = useState<ReceptionAppointmentsResult>();
  const [dailyLoading, setDailyLoading] = useState(false);
  const [dailyError, setDailyError] = useState<unknown>();

  // Local cache of patient profiles resolved for daily desk rows (no PII in Appointment DB)
  const [patientCache, setPatientCache] = useState<
    Record<string, PatientProfile | null>
  >({});
  const patientFetchedRef = useRef<Set<string>>(new Set());

  const [appointment, setAppointment] = useState<AppointmentSummary>();
  const [ticket, setTicket] = useState<QueueTicket>();
  const [checkKey, setCheckKey] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [refreshFailed, setRefreshFailed] = useState(false);

  // Fetch daily appointments for the reception desk
  useEffect(() => {
    if (!desk || !api.listReceptionAppointments) {
      setDailyLoading(false);
      return;
    }
    const controller = new AbortController();
    setDailyLoading(true);
    setDailyError(undefined);
    api
      .listReceptionAppointments(
        {
          date: dailyDate || today,
          doctorId: dailyDoctorId || undefined,
          state: dailyState || undefined,
          page: dailyPage,
          limit: dailyPageSize,
        },
        controller.signal,
      )
      .then(
        (result) => {
          if (controller.signal.aborted) return;
          const lastPage = Math.max(1, Math.ceil(result.total / dailyPageSize));
          if (dailyPage > lastPage) {
            setDailyPage(lastPage);
            return;
          }
          setDailyData(result);
        },
        (caught) => {
          if (!controller.signal.aborted) setDailyError(caught);
        },
      )
      .finally(() => {
        if (!controller.signal.aborted) setDailyLoading(false);
      });
    return () => controller.abort();
  }, [
    api,
    desk,
    dailyDate,
    dailyDoctorId,
    dailyState,
    dailyPage,
    dailyRevision,
    today,
  ]);

  // Resolve patient profiles for rows visible on the daily table
  const visiblePatientIds = useMemo(() => {
    const ids = new Set<string>();
    for (const item of dailyData?.items ?? []) {
      const pid = item.appointment?.patientId;
      if (typeof pid === 'string' && pid && !patientFetchedRef.current.has(pid))
        ids.add(pid);
    }
    return [...ids];
  }, [dailyData]);

  useEffect(() => {
    if (!desk || !patientApi || !visiblePatientIds.length) return;
    const controller = new AbortController();
    visiblePatientIds.forEach((id) => patientFetchedRef.current.add(id));
    Promise.allSettled(
      visiblePatientIds.map(async (id) => {
        const profile = await getFullPatientProfile(
          patientApi,
          id,
          controller.signal,
        );
        return [id, profile] as const;
      }),
    ).then((results) => {
      if (controller.signal.aborted) {
        visiblePatientIds.forEach((id) => patientFetchedRef.current.delete(id));
        return;
      }
      const next: Record<string, PatientProfile | null> = {};
      results.forEach((outcome, index) => {
        const id = visiblePatientIds[index];
        if (outcome.status === 'fulfilled') next[id] = outcome.value[1];
        else patientFetchedRef.current.delete(id);
      });
      if (Object.keys(next).length)
        setPatientCache((prev) => ({ ...prev, ...next }));
    });
    return () => controller.abort();
  }, [desk, patientApi, visiblePatientIds]);

  // Fetch appointments for a specific searched patient
  useEffect(() => {
    if (!listPatientId || !desk) {
      setListLoading(false);
      return;
    }
    const controller = new AbortController();
    setListLoading(true);
    setListError(undefined);
    setAppointments(undefined);
    const to = new Date(Date.parse(today + 'T00:00:00Z') + 86400000)
      .toISOString()
      .slice(0, 10);
    api
      .listAppointments(listPatientId, controller.signal, {
        page: String(listPage),
        limit: '20',
        ...(listScope === 'today' ? { from: today, to } : {}),
      })
      .then(
        (result) => {
          if (controller.signal.aborted) return;
          const lastPage = Math.max(1, Math.ceil(result.total / 20));
          if (listPage > lastPage) {
            setListPage(lastPage);
            return;
          }
          setAppointments(result.items);
          setListTotal(result.total);
        },
        (caught) => {
          if (!controller.signal.aborted) setListError(caught);
        },
      )
      .finally(() => {
        if (!controller.signal.aborted) setListLoading(false);
      });
    return () => controller.abort();
  }, [api, listPatientId, listPage, listScope, listRevision, desk, today]);

  // Search patient profiles (PT-002)
  useEffect(() => {
    if (!profileQuery || !patientApi?.search || (!desk && activeTab !== 'r02'))
      return;
    const controller = new AbortController();
    setProfileLoading(true);
    setProfiles(undefined);
    setError(undefined);
    patientApi
      .search(profileQuery, controller.signal, { page: profilePage, limit: 20 })
      .then(
        (result) => {
          if (controller.signal.aborted) return;
          const last = Math.max(1, Math.ceil(result.total / 20));
          if (profilePage > last) {
            setProfilePage(last);
            return;
          }
          setProfiles(result.items);
          setProfileTotal(result.total);
        },
        (caught) => {
          if (!controller.signal.aborted) setError(caught);
        },
      )
      .finally(() => {
        if (!controller.signal.aborted) setProfileLoading(false);
      });
    return () => controller.abort();
  }, [profileQuery, profilePage, profileRevision, patientApi, desk, activeTab]);

  function openAppointment(item: AppointmentSummary) {
    lookupRequest.current?.abort();
    setBusy(false);
    setRefreshFailed(false);
    setAppointment(item);
    const pid = item.appointment?.patientId;
    if (typeof pid === 'string' && patientCache[pid]) {
      setSelected(patientCache[pid] ?? undefined);
    } else if (pid !== selected?.id) {
      setSelected(undefined);
    }
    setTicket(undefined);
    setCheckKey(undefined);
    setError(undefined);
  }

  function closeCheckInDialog() {
    if (busy) return;
    setAppointment(undefined);
    setTicket(undefined);
    setCheckKey(undefined);
    setRefreshFailed(false);
  }

  function clearDesk() {
    lookupRequest.current?.abort();
    setBusy(false);
    setLookup('');
    setProfileQuery('');
    setProfileLoading(false);
    setProfiles(undefined);
    setListPatientId(undefined);
    setListScope('today');
    setAppointments(undefined);
    setSelected(undefined);
    setAppointment(undefined);
    setCheckKey(undefined);
    setTicket(undefined);
    setError(undefined);
    setRefreshFailed(false);
  }

  async function search(event: React.FormEvent) {
    event.preventDefault();
    if (lookup.trim().length < 2) return;
    lookupRequest.current?.abort();
    const controller = new AbortController();
    lookupRequest.current = controller;
    setProfileQuery('');
    setProfileLoading(false);
    setProfilePage(1);
    setProfileTotal(0);
    setBusy(true);
    setError(undefined);
    setProfiles(undefined);
    setSelected(undefined);
    setRefreshFailed(false);
    setAppointment(undefined);
    setTicket(undefined);
    setCheckKey(undefined);
    setAppointments(undefined);
    setListPatientId(undefined);
    setListPage(1);
    setListTotal(0);
    try {
      const query = lookup.trim();
      if (
        desk &&
        /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(query)
      ) {
        try {
          const result = await api.getAppointment(query, controller.signal);
          if (controller.signal.aborted) return;
          openAppointment(result);
          return;
        } catch (caught) {
          if (controller.signal.aborted) return;
          if ((caught as { status?: number }).status !== 404) throw caught;
        }
      }
      if (!controller.signal.aborted) {
        setProfileQuery(query);
        setProfileRevision((x) => x + 1);
      }
    } catch (caught) {
      if (!controller.signal.aborted) setError(caught);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  async function chooseProfile(profile: PatientProfile) {
    setSelected(profile);
    setPatientCache((prev) => ({ ...prev, [profile.id]: profile }));
    setRefreshFailed(false);
    setAppointment(undefined);
    setTicket(undefined);
    setCheckKey(undefined);
    if (activeTab === 'r02') return;
    setError(undefined);
    setAppointments(undefined);
    setListPatientId(profile.id);
    setListPage(1);
    setListTotal(0);
    setListRevision((value) => value + 1);
  }

  const checkPanel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (appointment) checkPanel.current?.scrollIntoView?.({ block: 'nearest' });
  }, [appointment]);

  useEffect(() => {
    if (!appointment) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !busy) closeCheckInDialog();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [appointment, busy]);

  const version = Number(appointment?.appointment?.version);
  const startAt = appointment?.appointment?.startAt;
  const sameDay = isSameVietnamDay(startAt, today);
  const canCheckIn =
    appointment?.state === 'CONFIRMED' &&
    appointment.chargeStatus === 'PAID' &&
    sameDay;
  const appointmentPatientId = appointment?.appointment?.patientId;

  useEffect(() => {
    if (typeof appointmentPatientId !== 'string' || !patientApi) return;
    const controller = new AbortController();
    getFullPatientProfile(
      patientApi,
      appointmentPatientId,
      controller.signal,
    ).then(
      (profile) => {
        if (!controller.signal.aborted) {
          setSelected(profile);
          setPatientCache((prev) => ({
            ...prev,
            [appointmentPatientId]: profile,
          }));
        }
      },
      (e) => {
        if (!controller.signal.aborted) setError(e);
      },
    );
    return () => controller.abort();
  }, [appointmentPatientId, patientApi]);

  async function refreshAppointment(id: string, controller: AbortController) {
    try {
      const fresh = await api.getAppointment(id, controller.signal);
      if (controller.signal.aborted) return;
      setAppointment(fresh);
      if (fresh.appointment?.patientId !== selected?.id) setSelected(undefined);
      setTicket(undefined);
      setCheckKey(undefined);
      setRefreshFailed(false);
      setError(
        new Error(
          'Lịch đã thay đổi. Vui lòng kiểm tra trạng thái mới trước khi xác nhận lại.',
        ),
      );
    } catch (caught) {
      if (!controller.signal.aborted) {
        setRefreshFailed(true);
        setError(caught);
      }
    }
  }

  async function checkIn() {
    if (
      !api.checkIn ||
      !appointment ||
      busy ||
      !version ||
      !canCheckIn ||
      refreshFailed
    )
      return;
    lookupRequest.current?.abort();
    const controller = new AbortController();
    lookupRequest.current = controller;
    const id = appointment.appointmentId;
    const key = checkKey ?? crypto.randomUUID();
    setCheckKey(key);
    setBusy(true);
    setError(undefined);
    try {
      const result = await api.checkIn(id, version, key, controller.signal);
      if (!controller.signal.aborted) {
        setTicket(result);
        setListRevision((value) => value + 1);
        setDailyRevision((value) => value + 1);
      }
    } catch (caught) {
      if (controller.signal.aborted) return;
      if (
        (caught as { status?: number; code?: string })?.status === 409 &&
        (caught as { code?: string })?.code === 'VERSION_CONFLICT'
      ) {
        await refreshAppointment(id, controller);
      } else setError(caught);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  const tabs: Array<[string, string, typeof Search]> = [
    ['r01', 'Bàn tiếp đón', ClipboardList],
    ['r02', 'Đặt lịch hộ', CalendarDays],
    ['r05', 'Quản lý hàng chờ', Users],
  ];

  const doctorNameById = useMemo(
    () => new Map(labels.doctors.map((d) => [d.id, d.displayName])),
    [labels.doctors],
  );

  function renderRowAction(item: AppointmentSummary) {
    const justCheckedIn = ticket?.appointmentId === item.appointmentId;
    const alreadyReceived =
      justCheckedIn ||
      ['CHECKED_IN', 'IN_SERVICE', 'COMPLETED'].includes(item.state);
    if (alreadyReceived) {
      return (
        <button
          type="button"
          className="button button-secondary"
          disabled={busy || justCheckedIn}
          onClick={() => openAppointment(item)}
        >
          Đã nhận
        </button>
      );
    }
    if (isCheckInReady(item, today)) {
      return (
        <button
          type="button"
          className="button button-primary"
          disabled={busy}
          onClick={() => openAppointment(item)}
        >
          Check-in
        </button>
      );
    }
    return (
      <button
        type="button"
        className="button button-secondary"
        disabled={busy}
        onClick={() => openAppointment(item)}
      >
        Chi tiết
      </button>
    );
  }

  const summary = dailyData?.summary;

  return (
    <section className="page-content quan-workflow reception-design">
      <div className="page-heading">
        <div>
          <h1>Tiếp nhận bệnh nhân</h1>
          <p>Ngày làm việc · {today.split('-').reverse().join('/')}</p>
        </div>
      </div>
      <nav className="quan-tabs" aria-label="Nghiệp vụ tiếp đón">
        {tabs.map(([id, label, Icon]) => (
          <button
            key={id}
            disabled={busy}
            type="button"
            className={
              'button ' +
              (activeTab === id ? 'button-primary' : 'button-secondary')
            }
            aria-current={activeTab === id ? 'page' : undefined}
            onClick={() => {
              if (activeTab === id) return;
              clearDesk();
              setParams((current) => {
                const next = new URLSearchParams(current);
                next.set('tab', id);
                if (id !== 'r05') {
                  next.delete('queuePage');
                  next.delete('doctorId');
                  next.delete('ticketType');
                }
                return next;
              });
            }}
          >
            <Icon size={16} aria-hidden />
            {label}
          </button>
        ))}
      </nav>

      {!queueVisible && (
        <>
          {error != null && (
            <ErrorPanel
              error={error}
              onRetry={
                profileQuery
                  ? () => setProfileRevision((x) => x + 1)
                  : undefined
              }
            />
          )}

          {desk && summary && (
            <section
              className="reception-kpis"
              aria-label="Thống kê lịch hẹn trong ngày"
            >
              <article className="kpi-card" data-tone="neutral">
                <span>Tổng lịch</span>
                <strong>{summary.total}</strong>
              </article>
              <article className="kpi-card" data-tone="warning">
                <span>Chờ đến</span>
                <strong>{summary.waitingArrival}</strong>
              </article>
              <article className="kpi-card" data-tone="success">
                <span>Đã tiếp nhận</span>
                <strong>{summary.checkedIn}</strong>
              </article>
              <article className="kpi-card" data-tone="danger">
                <span>Vắng mặt</span>
                <strong>{summary.noShow}</strong>
              </article>
            </section>
          )}

          {(desk || activeTab === 'r02') && (
            <>
              <form className="search-panel desk-search" onSubmit={search}>
                <h2>
                  {desk ? 'Tra cứu nhanh người bệnh' : 'Đặt lịch hộ tại quầy'}
                </h2>
                <label>
                  {desk
                    ? 'Mã lịch hẹn, số điện thoại hoặc tên người khám'
                    : 'Số điện thoại hoặc tên người khám'}
                  <input
                    ref={input}
                    required
                    minLength={2}
                    autoComplete="off"
                    disabled={busy}
                    placeholder={
                      desk
                        ? 'Nhập tên, SĐT hoặc dán mã lịch đầy đủ'
                        : 'Nhập tên hoặc số điện thoại'
                    }
                    value={lookup}
                    onChange={(event) => {
                      if (appointment || selected || profileQuery || error)
                        clearDesk();
                      setLookup(event.target.value);
                    }}
                  />
                </label>
                <button
                  className="button button-primary"
                  disabled={busy || lookup.trim().length < 2}
                >
                  <Search size={16} aria-hidden />
                  Tra cứu
                </button>
                {lookup && (
                  <button
                    type="button"
                    className="button button-secondary"
                    disabled={busy}
                    onClick={() => {
                      clearDesk();
                      input.current?.focus();
                    }}
                  >
                    Tra cứu mới
                  </button>
                )}
              </form>

              {profileLoading && <Loading label="Đang tìm hồ sơ" />}
              {profiles?.length === 0 && <p>Không tìm thấy hồ sơ phù hợp.</p>}
              <div className="quan-list desk-results">
                {profiles?.map((profile) => (
                  <article
                    className="state-card quan-actions"
                    aria-current={selected?.id === profile.id}
                    key={profile.id}
                  >
                    <strong>{profile.fullName}</strong>{' '}
                    <span>
                      {formatBirthDate(profile.birthDate)} ·{' '}
                      {sexLabel(profile.sex)} · {profile.contactPhone}
                    </span>
                    <button
                      className="button button-secondary"
                      disabled={busy}
                      onClick={() => void chooseProfile(profile)}
                    >
                      {desk ? 'Xem lịch hẹn' : 'Chọn hồ sơ'}
                    </button>
                  </article>
                ))}
              </div>
              {profiles && profileTotal > 20 && !profileLoading && (
                <nav className="pagination" aria-label="Phân trang tìm hồ sơ">
                  <span>
                    {profileTotal} hồ sơ · Trang {profilePage} /{' '}
                    {Math.max(1, Math.ceil(profileTotal / 20))}
                  </span>
                  <button
                    className="button button-secondary"
                    disabled={profilePage === 1}
                    onClick={() => setProfilePage((p) => p - 1)}
                  >
                    Hồ sơ trước
                  </button>
                  <button
                    className="button button-secondary"
                    disabled={profilePage * 20 >= profileTotal}
                    onClick={() => setProfilePage((p) => p + 1)}
                  >
                    Hồ sơ tiếp
                  </button>
                </nav>
              )}

              {desk && listPatientId && (
                <section className="state-card reception-table">
                  <div className="table-header-row">
                    <h2>Lịch hẹn của {selected?.fullName ?? 'người khám'}</h2>
                    <div className="search-panel inline-controls">
                      <label>
                        Phạm vi lịch
                        <select
                          value={listScope}
                          onChange={(event) => {
                            setListScope(event.target.value as 'today' | 'all');
                            setListPage(1);
                          }}
                        >
                          <option value="today">Hôm nay</option>
                          <option value="all">Tất cả</option>
                        </select>
                      </label>
                      {!listLoading && !listError && appointments && (
                        <span className="count-chip">{listTotal} lịch hẹn</span>
                      )}
                    </div>
                  </div>
                  {listLoading && <Loading label="Đang tải lịch hẹn" />}
                  {listError != null && (
                    <ErrorPanel
                      error={listError}
                      onRetry={() => setListRevision((value) => value + 1)}
                    />
                  )}
                  {!listLoading &&
                    listError == null &&
                    appointments?.length === 0 && (
                      <p>
                        {listScope === 'today'
                          ? 'Hôm nay chưa có lịch hẹn.'
                          : 'Hồ sơ chưa có lịch hẹn.'}
                      </p>
                    )}
                  {!listLoading &&
                    listError == null &&
                    appointments &&
                    appointments.length > 0 && (
                      <>
                        <div className="table-scroll">
                          <table>
                            <thead>
                              <tr>
                                <th>Giờ hẹn</th>
                                <th>Mã đặt lịch</th>
                                <th>Thanh toán</th>
                                <th>Trạng thái</th>
                                <th>Thao tác</th>
                              </tr>
                            </thead>
                            <tbody>
                              {appointments.map((item) => (
                                <tr key={item.appointmentId}>
                                  <td>
                                    {formatAppointmentTime(
                                      item.appointment?.startAt,
                                    )}
                                  </td>
                                  <td>
                                    <span title={item.appointmentId}>
                                      {shortAppointmentId(item.appointmentId)}
                                    </span>
                                    <br />
                                    <small>
                                      {typeof item.appointment?.room ===
                                        'string' && item.appointment.room
                                        ? 'Phòng ' + item.appointment.room
                                        : 'Chưa có phòng'}
                                    </small>
                                  </td>
                                  <td>
                                    <span
                                      className="status-pill"
                                      data-tone={chargeTone(
                                        item.chargeStatus ?? 'PENDING',
                                      )}
                                    >
                                      {chargeLabels[
                                        item.chargeStatus ?? 'PENDING'
                                      ] ?? 'Chưa rõ'}
                                    </span>
                                  </td>
                                  <td>
                                    <span
                                      className="status-pill"
                                      data-tone={appointmentTone(item.state)}
                                    >
                                      {appointmentLabels[item.state] ??
                                        item.state}
                                    </span>
                                  </td>
                                  <td>{renderRowAction(item)}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        {listTotal > 20 && (
                          <nav
                            className="pagination"
                            aria-label="Phân trang lịch bệnh nhân"
                          >
                            <button
                              className="button button-secondary"
                              disabled={listPage === 1}
                              onClick={() => setListPage((value) => value - 1)}
                            >
                              Trang trước
                            </button>
                            <span>
                              Trang {listPage} /{' '}
                              {Math.max(1, Math.ceil(listTotal / 20))}
                            </span>
                            <button
                              className="button button-secondary"
                              disabled={listPage >= Math.ceil(listTotal / 20)}
                              onClick={() => setListPage((value) => value + 1)}
                            >
                              Trang sau
                            </button>
                          </nav>
                        )}
                      </>
                    )}
                </section>
              )}

              {desk && api.listReceptionAppointments && (
                <section
                  className="state-card reception-table daily-desk-table"
                  aria-label="Danh sách lịch hẹn trong ngày"
                >
                  <div className="table-header-row">
                    <div>
                      <h2>Lịch hẹn trong ngày</h2>
                      <p className="field-hint">
                        Hiển thị lịch hẹn ngày{' '}
                        {(dailyDate || today).split('-').reverse().join('/')}{' '}
                        {dailyData
                          ? `· ${dailyData.total} lịch khớp bộ lọc`
                          : ''}
                      </p>
                    </div>
                    <div className="daily-filters">
                      <label htmlFor="desk-date">
                        Ngày khám
                        <input
                          id="desk-date"
                          type="date"
                          value={dailyDate}
                          disabled={dailyLoading}
                          onChange={(event) => {
                            setDailyDate(event.target.value || today);
                            setDailyPage(1);
                          }}
                        />
                      </label>
                      {dailyDate !== today && (
                        <button
                          type="button"
                          className="button button-secondary"
                          onClick={() => {
                            setDailyDate(today);
                            setDailyPage(1);
                          }}
                        >
                          Hôm nay
                        </button>
                      )}
                      <label htmlFor="desk-doctor">
                        Bác sĩ
                        <select
                          id="desk-doctor"
                          value={dailyDoctorId}
                          disabled={dailyLoading}
                          onChange={(event) => {
                            setDailyDoctorId(event.target.value);
                            setDailyPage(1);
                          }}
                        >
                          <option value="">Tất cả bác sĩ</option>
                          {labels.doctors
                            .filter((d) => d.status === 'ACTIVE')
                            .map((d) => (
                              <option key={d.id} value={d.id}>
                                {d.displayName}
                              </option>
                            ))}
                        </select>
                      </label>
                      <label htmlFor="desk-state">
                        Trạng thái
                        <select
                          id="desk-state"
                          value={dailyState}
                          disabled={dailyLoading}
                          onChange={(event) => {
                            setDailyState(event.target.value);
                            setDailyPage(1);
                          }}
                        >
                          {stateOptions.map(([value, label]) => (
                            <option key={value || 'ALL'} value={value}>
                              {label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <button
                        type="button"
                        className="button button-secondary"
                        disabled={dailyLoading}
                        onClick={() => setDailyRevision((x) => x + 1)}
                      >
                        <RefreshCw size={15} aria-hidden />
                        Làm mới
                      </button>
                    </div>
                  </div>

                  {dailyLoading && !dailyData && (
                    <Loading label="Đang tải danh sách lịch hẹn trong ngày" />
                  )}
                  {dailyError != null && (
                    <ErrorPanel
                      error={dailyError}
                      onRetry={() => setDailyRevision((x) => x + 1)}
                    />
                  )}
                  {!dailyLoading &&
                    dailyError == null &&
                    dailyData?.items.length === 0 && (
                      <p className="field-hint">
                        Không có lịch hẹn phù hợp bộ lọc trong ngày này.
                      </p>
                    )}
                  {dailyData && dailyData.items.length > 0 && (
                    <>
                      <div className="table-scroll">
                        <table>
                          <thead>
                            <tr>
                              <th>Giờ</th>
                              <th>Người khám</th>
                              <th>Phòng &amp; bác sĩ</th>
                              <th>Thanh toán</th>
                              <th>Trạng thái</th>
                              <th>Thao tác</th>
                            </tr>
                          </thead>
                          <tbody>
                            {dailyData.items.map((item) => {
                              const pid =
                                typeof item.appointment?.patientId === 'string'
                                  ? item.appointment.patientId
                                  : '';
                              const person = pid ? patientCache[pid] : null;
                              const did =
                                typeof item.appointment?.doctorId === 'string'
                                  ? item.appointment.doctorId
                                  : '';
                              const doctorName =
                                (did && doctorNameById.get(did)) || '';
                              const room =
                                typeof item.appointment?.room === 'string' &&
                                item.appointment.room
                                  ? item.appointment.room
                                  : 'Chưa có phòng';
                              return (
                                <tr key={item.appointmentId}>
                                  <td className="time-cell">
                                    <strong>
                                      {formatAppointmentClock(
                                        item.appointment?.startAt,
                                      )}
                                    </strong>
                                  </td>
                                  <td>
                                    <strong>
                                      {person?.fullName ??
                                        (pid
                                          ? `Hồ sơ ${shortAppointmentId(pid)}`
                                          : 'Chưa rõ người khám')}
                                    </strong>
                                    <br />
                                    <small>
                                      {person?.contactPhone
                                        ? `${person.contactPhone} · `
                                        : ''}
                                      <span title={item.appointmentId}>
                                        Lịch{' '}
                                        {shortAppointmentId(item.appointmentId)}
                                      </span>
                                    </small>
                                  </td>
                                  <td>
                                    <span>{room}</span>
                                    {doctorName && (
                                      <>
                                        <br />
                                        <small>{doctorName}</small>
                                      </>
                                    )}
                                  </td>
                                  <td>
                                    <span
                                      className="status-pill"
                                      data-tone={chargeTone(
                                        item.chargeStatus ?? 'PENDING',
                                      )}
                                    >
                                      {chargeLabels[
                                        item.chargeStatus ?? 'PENDING'
                                      ] ?? 'Chưa rõ'}
                                    </span>
                                  </td>
                                  <td>
                                    <span
                                      className="status-pill"
                                      data-tone={appointmentTone(item.state)}
                                    >
                                      {appointmentLabels[item.state] ??
                                        item.state}
                                    </span>
                                  </td>
                                  <td>{renderRowAction(item)}</td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                      {dailyData.total > dailyPageSize && (
                        <nav
                          className="pagination"
                          aria-label="Phân trang lịch hẹn trong ngày"
                        >
                          <button
                            type="button"
                            className="button button-secondary"
                            disabled={dailyPage <= 1 || dailyLoading}
                            onClick={() => setDailyPage((p) => p - 1)}
                          >
                            Trước
                          </button>
                          <span>
                            Trang {dailyPage} /{' '}
                            {Math.max(
                              1,
                              Math.ceil(dailyData.total / dailyPageSize),
                            )}
                          </span>
                          <button
                            type="button"
                            className="button button-secondary"
                            disabled={
                              dailyPage * dailyPageSize >= dailyData.total ||
                              dailyLoading
                            }
                            onClick={() => setDailyPage((p) => p + 1)}
                          >
                            Sau
                          </button>
                        </nav>
                      )}
                    </>
                  )}
                </section>
              )}

              {activeTab === 'r02' && selected && catalog && (
                <AvailableSlots
                  key={selected.id}
                  api={api}
                  catalog={catalog}
                  assistedPatient={selected}
                />
              )}
            </>
          )}

          {desk && appointment && (
            <div
              className="checkin-dialog-backdrop"
              onClick={(event) => {
                if (event.target === event.currentTarget) closeCheckInDialog();
              }}
            >
              <section
                ref={checkPanel}
                role="dialog"
                aria-modal="true"
                aria-labelledby="checkin-dialog-title"
                className="checkin-dialog"
              >
                <header className="checkin-dialog-header">
                  <h2 id="checkin-dialog-title">
                    Đối chiếu thông tin và cấp số khám
                  </h2>
                  <button
                    type="button"
                    className="button button-secondary dialog-close-btn"
                    disabled={busy}
                    onClick={closeCheckInDialog}
                  >
                    <X size={16} aria-hidden />
                    Đóng
                  </button>
                </header>
                <div className="reception-checkin">
                  <div className="state-card">
                    {selected && (
                      <header className="desk-person">
                        <h3>{selected.fullName}</h3>
                        <p>
                          {formatBirthDate(selected.birthDate)} ·{' '}
                          {sexLabel(selected.sex)} · {selected.contactPhone}
                        </p>
                      </header>
                    )}
                    <dl className="detail-grid">
                      <div>
                        <dt>Phòng khám</dt>
                        <dd>
                          {(typeof appointment.appointment?.room === 'string' &&
                            appointment.appointment.room) ||
                            'Chưa có phòng'}
                        </dd>
                      </div>
                      <div>
                        <dt>Giờ khám</dt>
                        <dd>
                          {formatAppointmentTime(
                            appointment.appointment?.startAt,
                          )}
                        </dd>
                      </div>
                      <div>
                        <dt>Trạng thái</dt>
                        <dd>
                          <span
                            className="status-pill"
                            data-tone={appointmentTone(
                              ticket ? 'CHECKED_IN' : appointment.state,
                            )}
                          >
                            {ticket
                              ? 'Đã tiếp nhận'
                              : (appointmentLabels[appointment.state] ??
                                appointment.state)}
                          </span>
                        </dd>
                      </div>
                      <div>
                        <dt>Phí khám</dt>
                        <dd>
                          <span
                            className="status-pill"
                            data-tone={chargeTone(
                              appointment.chargeStatus ?? 'PENDING',
                            )}
                          >
                            {chargeLabels[
                              appointment.chargeStatus ?? 'PENDING'
                            ] ?? 'Chưa rõ'}
                          </span>
                        </dd>
                      </div>
                    </dl>
                    <details className="desk-ids">
                      <summary>
                        Mã đối chiếu ·{' '}
                        {shortAppointmentId(appointment.appointmentId)}
                      </summary>
                      <p>Mã lịch · {appointment.appointmentId}</p>
                      <p>Mã hồ sơ · {String(appointmentPatientId ?? '—')}</p>
                    </details>
                    {ticket ? (
                      <p role="status">
                        Đã tiếp nhận ·{' '}
                        {ticket.ticketType === 'RETURN'
                          ? 'Tái khám'
                          : 'Khám lần đầu'}
                      </p>
                    ) : (
                      <button
                        className="button button-primary"
                        disabled={
                          busy || !version || !canCheckIn || refreshFailed
                        }
                        onClick={() => void checkIn()}
                      >
                        Xác nhận check-in
                      </button>
                    )}
                    {refreshFailed && appointment && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={async () => {
                          lookupRequest.current?.abort();
                          const controller = new AbortController();
                          lookupRequest.current = controller;
                          setBusy(true);
                          await refreshAppointment(
                            appointment.appointmentId,
                            controller,
                          );
                          if (!controller.signal.aborted) setBusy(false);
                        }}
                      >
                        Tải lại lịch
                      </button>
                    )}
                    {!ticket && !canCheckIn && (
                      <p className="field-hint">
                        {appointment.state !== 'CONFIRMED'
                          ? 'Chỉ tiếp nhận lịch đã xác nhận và chưa check-in.'
                          : !sameDay
                            ? 'Chỉ tiếp nhận người bệnh trong đúng ngày hẹn.'
                            : 'Chưa xác nhận đã thanh toán phí khám.'}
                      </p>
                    )}
                  </div>
                  <aside className="state-card checkin-ticket">
                    {ticket ? (
                      <>
                        <CheckCircle2 size={26} aria-hidden />
                        <h3>PHIẾU KHÁM NGOẠI TRÚ</h3>
                        <strong>
                          #{ticket.ticketId.slice(0, 8).toUpperCase()}
                        </strong>
                        <p>Đã check-in thành công.</p>
                        <details className="desk-ids">
                          <summary>Mã phiếu đầy đủ</summary>
                          {ticket.ticketId}
                        </details>
                        <button
                          className="button button-primary"
                          onClick={() => {
                            clearDesk();
                            input.current?.focus();
                          }}
                        >
                          Tiếp nhận người tiếp theo
                        </button>
                      </>
                    ) : (
                      <>
                        <ClipboardList size={26} aria-hidden />
                        <h3>KIỂM TRA TRƯỚC KHI TIẾP NHẬN</h3>
                        <ul>
                          {[
                            [
                              'Lịch đã xác nhận',
                              appointment.state === 'CONFIRMED',
                            ],
                            ['Đúng ngày hẹn', sameDay],
                            [
                              'Đã thu phí khám',
                              appointment.chargeStatus === 'PAID',
                            ],
                          ].map(([label, ok]) => (
                            <li key={String(label)} data-ok={Boolean(ok)}>
                              <span>{label}</span>
                              <b>{ok ? 'Đạt' : 'Chưa đạt'}</b>
                            </li>
                          ))}
                        </ul>
                        <p>
                          Đối chiếu họ tên và ngày sinh trước khi cấp phiếu.
                        </p>
                      </>
                    )}
                  </aside>
                </div>
              </section>
            </div>
          )}
        </>
      )}

      {queueVisible && (
        <ReceptionWaitingQueue
          api={api}
          catalog={catalog}
          patientApi={patientApi}
          dispatch
        />
      )}
    </section>
  );
}
