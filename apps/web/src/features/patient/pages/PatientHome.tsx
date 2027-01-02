import {
  Bell,
  CalendarDays,
  CalendarPlus,
  CheckCircle2,
  ChevronRight,
  Clock,
  ContactRound,
  FileHeart,
  FlaskConical,
  PhoneCall,
  Pill,
  Receipt,
  Smartphone,
  Sparkles,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import type {
  AppointmentApi,
  AppointmentSummary,
} from '../../appointment/types';
import {
  appointmentLabels,
  appointmentTone,
  formatAppointmentTime,
  shortAppointmentId,
} from '../../appointment/display';
import type { PatientApi } from '../types';
import { ErrorPanel } from '../../../shared/ui/ErrorPanel';
import '../patient.css';
import './patient-home.css';

const quickActions = [
  {
    to: '/patient/appointments/new',
    title: 'Đặt lịch khám',
    subtitle: 'Chọn khoa, bác sĩ và khung giờ trống',
    icon: CalendarPlus,
    accent: 'primary',
  },
  {
    to: '/patient/appointments',
    title: 'Lịch khám của tôi',
    subtitle: 'Xem chi tiết, đổi hoặc hủy lịch hẹn',
    icon: CalendarDays,
    accent: 'blue',
  },
  {
    to: '/patient/profiles',
    title: 'Hồ sơ sức khỏe',
    subtitle: 'Quản lý hồ sơ bản thân và người thân',
    icon: ContactRound,
    accent: 'indigo',
  },
  {
    to: '/patient/lab-results',
    title: 'Kết quả xét nghiệm',
    subtitle: 'Tra cứu kết quả đã được công bố',
    icon: FlaskConical,
    accent: 'success',
  },
  {
    to: '/patient/medical-records',
    title: 'Đơn thuốc đã ký',
    subtitle: 'Xem bệnh án và đơn thuốc bác sĩ kê',
    icon: FileHeart,
    accent: 'teal',
  },
  {
    to: '/patient/medications',
    title: 'Trạng thái cấp thuốc',
    subtitle: 'Theo dõi giữ thuốc và nhận tại quầy dược',
    icon: Pill,
    accent: 'warning',
  },
  {
    to: '/patient/billing',
    title: 'Viện phí & biên nhận',
    subtitle: 'Thanh toán và tra cứu biên nhận',
    icon: Receipt,
    accent: 'pink',
  },
  {
    to: '/notifications',
    title: 'Thông báo',
    subtitle: 'Nhắc lịch hẹn và cập nhật quá trình khám',
    icon: Bell,
    accent: 'amber',
  },
] as const;

export function PatientHome({
  patientApi,
  appointmentApi,
}: {
  patientApi?: PatientApi;
  appointmentApi?: AppointmentApi;
}) {
  const navigate = useNavigate();
  const [upcoming, setUpcoming] = useState<
    (AppointmentSummary & { patientName: string }) | null
  >();
  const [error, setError] = useState<unknown>();

  useEffect(() => {
    if (!patientApi || !appointmentApi) return;
    const controller = new AbortController();
    const { signal } = controller;
    setUpcoming(undefined);
    setError(undefined);
    async function load() {
      const { items: profiles } = await patientApi!.list(1, 100, signal);
      const from = new Intl.DateTimeFormat('sv-SE', {
        dateStyle: 'short',
        timeZone: 'Asia/Ho_Chi_Minh',
      }).format(Date.now());
      const pages = await Promise.all(
        profiles
          .filter((profile) => profile.active !== false)
          .map(async (profile) => {
            const results = await Promise.all(
              ['CONFIRMED', 'PENDING_PAYMENT'].map((state) =>
                appointmentApi!.listAppointments(profile.id, signal, {
                  from,
                  state,
                }),
              ),
            );
            return results
              .flatMap((page) => page.items)
              .map((item) => ({
                ...item,
                patientName: profile.fullName,
              }));
          }),
      );
      const start = (item: AppointmentSummary) =>
        Date.parse(String(item.appointment?.startAt ?? ''));
      const next = pages
        .flat()
        .filter(
          (item) =>
            ['CONFIRMED', 'PENDING_PAYMENT'].includes(item.state) &&
            start(item) >= Date.now(),
        )
        .sort((a, b) => start(a) - start(b))[0];
      if (!signal.aborted) setUpcoming(next ?? null);
    }
    void load().catch((caught) => {
      if (!signal.aborted) setError(caught);
    });
    return () => controller.abort();
  }, [patientApi, appointmentApi]);

  function openAssistant() {
    const launcher =
      document.querySelector<HTMLButtonElement>('.hqh-chat-launch');
    if (launcher && !launcher.hidden) {
      launcher.click();
      return;
    }
    navigate('/patient/appointments/new');
  }

  return (
    <div className="page-content quan-workflow patient-home-design">
      <section
        className="home-portal-hero"
        aria-label="Cổng dịch vụ bệnh nhân HQH Care"
      >
        <div className="home-hero-header">
          <p className="home-hero-eyebrow">
            HQH CARE · CHĂM SÓC SỨC KHỎE NGOẠI TRÚ
          </p>
          <h1>Hôm nay bạn cần hỗ trợ gì?</h1>
          <p className="home-hero-subtitle">
            Đặt lịch khám, tra cứu kết quả xét nghiệm và theo dõi đơn thuốc tại
            một nơi.
          </p>
          <div className="home-hero-guidance">
            <button
              type="button"
              className="home-ai-trigger"
              onClick={openAssistant}
            >
              <Sparkles size={16} aria-hidden="true" />
              <span>Chưa biết chọn chuyên khoa? Hỏi trợ lý AI</span>
            </button>
            <span className="home-hero-trust">
              Đồng bộ lịch hẹn và hồ sơ trên Web &amp; ứng dụng Android HQH
              Care.
            </span>
          </div>
        </div>

        <div className="home-hero-columns">
          <nav className="home-action-grid" aria-label="Tiện ích bệnh nhân">
            {quickActions.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className="home-action-card"
                  data-accent={item.accent}
                >
                  <span className="home-action-icon" aria-hidden="true">
                    <Icon size={22} />
                  </span>
                  <div className="home-action-copy">
                    <strong>{item.title}</strong>
                    <span>{item.subtitle}</span>
                  </div>
                  <ChevronRight
                    size={18}
                    className="home-action-chevron"
                    aria-hidden="true"
                  />
                </Link>
              );
            })}
          </nav>

          <aside
            className="home-upcoming-device"
            aria-label="Lịch khám sắp tới"
          >
            <div className="device-topbar">
              <div className="device-brand">
                <span className="device-brand-pill">HQH</span>
                <span>Lịch khám sắp tới</span>
              </div>
              <Link to="/patient/appointments" className="device-all-link">
                Xem tất cả →
              </Link>
            </div>

            <div className="device-body">
              {!patientApi ? (
                <div className="device-empty">
                  <span className="device-empty-icon" aria-hidden="true">
                    <Smartphone size={24} />
                  </span>
                  <h2>Theo dõi sức khỏe mọi lúc</h2>
                  <p>
                    Đăng nhập để xem lịch hẹn, kết quả xét nghiệm và đơn thuốc
                    đồng bộ trên Web &amp; ứng dụng di động.
                  </p>
                  <Link
                    to="/login"
                    className="button button-primary device-cta"
                  >
                    Đăng nhập ngay
                  </Link>
                  <ul
                    className="device-highlights"
                    aria-label="Tiện ích cổng bệnh nhân"
                  >
                    <li>
                      <CheckCircle2 size={15} aria-hidden="true" />
                      <span>Đặt khám &amp; giữ khung giờ trực tuyến</span>
                    </li>
                    <li>
                      <CheckCircle2 size={15} aria-hidden="true" />
                      <span>Tra cứu kết quả xét nghiệm &amp; toa thuốc</span>
                    </li>
                    <li>
                      <PhoneCall size={15} aria-hidden="true" />
                      <span>
                        Tổng đài hỗ trợ: <strong>1900 7178</strong>
                      </span>
                    </li>
                  </ul>
                </div>
              ) : error != null ? (
                <ErrorPanel error={error} />
              ) : upcoming === undefined ? (
                <p role="status" className="device-loading">
                  Đang tải lịch khám…
                </p>
              ) : upcoming ? (
                <div className="device-ticket">
                  <div className="device-ticket-head">
                    <span className="device-code">
                      Mã lịch {shortAppointmentId(upcoming.appointmentId)}
                    </span>
                    <span
                      className="home-status-badge"
                      data-tone={appointmentTone(upcoming.state)}
                    >
                      {appointmentLabels[upcoming.state] ?? upcoming.state}
                    </span>
                  </div>

                  <div className="device-time-box">
                    <Clock size={18} aria-hidden="true" />
                    <strong>
                      {formatAppointmentTime(upcoming.appointment?.startAt)}
                    </strong>
                  </div>

                  <dl className="device-meta">
                    <div>
                      <dt>Người khám</dt>
                      <dd>{upcoming.patientName}</dd>
                    </div>
                    {typeof upcoming.appointment?.room === 'string' &&
                      upcoming.appointment.room && (
                        <div>
                          <dt>Phòng khám</dt>
                          <dd>{upcoming.appointment.room}</dd>
                        </div>
                      )}
                  </dl>

                  <p className="device-hint">
                    Vui lòng đến trước giờ hẹn để làm thủ tục tiếp nhận tại
                    quầy.
                  </p>

                  <Link
                    to={
                      '/patient/appointments/' +
                      encodeURIComponent(upcoming.appointmentId)
                    }
                    className="button button-primary device-cta"
                  >
                    Xem thông tin lịch khám →
                  </Link>
                </div>
              ) : (
                <div className="device-empty">
                  <span className="device-empty-icon" aria-hidden="true">
                    <CalendarPlus size={24} />
                  </span>
                  <h2>Chưa có lịch khám sắp tới</h2>
                  <p>
                    Chọn bác sĩ và khung giờ phù hợp để đặt lịch khám trực
                    tuyến.
                  </p>
                  <Link
                    to="/patient/appointments/new"
                    className="button button-primary device-cta"
                  >
                    Đặt lịch khám ngay
                  </Link>
                  <ul
                    className="device-highlights"
                    aria-label="Hỗ trợ đặt khám"
                  >
                    <li>
                      <CheckCircle2 size={15} aria-hidden="true" />
                      <span>Chọn đúng chuyên khoa &amp; bác sĩ</span>
                    </li>
                    <li>
                      <PhoneCall size={15} aria-hidden="true" />
                      <span>
                        Hỗ trợ đặt lịch: <strong>1900 7178</strong>
                      </span>
                    </li>
                  </ul>
                </div>
              )}
            </div>
          </aside>
        </div>
      </section>
    </div>
  );
}
