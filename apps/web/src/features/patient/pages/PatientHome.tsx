import {
  Activity,
  ArrowRight,
  Baby,
  Bell,
  Bot,
  Brain,
  CalendarCheck2,
  CalendarDays,
  CalendarPlus,
  CheckCircle2,
  ChevronRight,
  Clock,
  ContactRound,
  Eye,
  FileHeart,
  FlaskConical,
  HeartPulse,
  PhoneCall,
  Pill,
  Receipt,
  Search,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  UserRoundCheck,
  Wind,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import type {
  AppointmentApi,
  AppointmentSummary,
} from '../../appointment/types';
import type { CatalogApi, Department, Doctor } from '../../catalog/types';
import {
  appointmentLabels,
  appointmentTone,
  formatAppointmentClock,
  formatAppointmentTime,
  shortAppointmentId,
} from '../../appointment/display';
import type { PatientApi } from '../types';
import { ErrorPanel } from '../../../shared/ui/ErrorPanel';
import { Skeleton } from '../../../shared/ui/Skeleton';
import '../patient.css';
import './patient-home.css';

const quickActions = [
  {
    to: '/patient/appointments/new',
    title: 'Đặt lịch khám',
    subtitle: 'Chọn bác sĩ, khung giờ phù hợp',
    icon: CalendarPlus,
    accent: 'primary',
  },
  {
    to: '/patient/appointments',
    title: 'Lịch khám của tôi',
    subtitle: 'Xem chi tiết, đổi hoặc hủy lịch',
    icon: CalendarDays,
    accent: 'blue',
  },
  {
    to: '/patient/profiles',
    title: 'Hồ sơ sức khỏe',
    subtitle: 'Lưu trữ & quản lý hồ sơ gia đình',
    icon: ContactRound,
    accent: 'indigo',
  },
  {
    to: '/patient/lab-results',
    title: 'Kết quả xét nghiệm',
    subtitle: 'Xem kết quả LAB đã công bố',
    icon: FlaskConical,
    accent: 'success',
  },
  {
    to: '/patient/medical-records',
    title: 'Đơn thuốc đã ký',
    subtitle: 'Xem bệnh án và toa bác sĩ kê',
    icon: FileHeart,
    accent: 'teal',
  },
  {
    to: '/patient/medications',
    title: 'Trạng thái cấp thuốc',
    subtitle: 'Theo dõi nhận thuốc tại quầy dược',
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
    subtitle: 'Nhắc lịch hẹn & cập nhật khám',
    icon: Bell,
    accent: 'violet',
  },
] as const;

const specialtyAccents = [
  'primary',
  'danger',
  'blue',
  'warning',
  'indigo',
  'violet',
] as const;

const aiSamplePrompts = [
  'Đau đầu, chóng mặt nên khám khoa nào?',
  'Ho kéo dài kèm sốt nhẹ cần kiểm tra gì?',
  'Xem kết quả xét nghiệm và đơn thuốc ở đâu?',
] as const;

const careJourneySteps = [
  {
    step: '01',
    title: 'Đặt lịch trực tuyến',
    desc: 'Chọn chuyên khoa, bác sĩ và khung giờ trống chủ động.',
    icon: CalendarCheck2,
  },
  {
    step: '02',
    title: 'Check-in nhanh tại quầy',
    desc: 'Xác nhận mã lịch hẹn và nhận số thứ tự khám ngay.',
    icon: UserRoundCheck,
  },
  {
    step: '03',
    title: 'Khám & Xét nghiệm',
    desc: 'Bác sĩ chẩn đoán, chỉ định cận lâm sàng đồng bộ.',
    icon: Stethoscope,
  },
  {
    step: '04',
    title: 'Nhận đơn & Cấp thuốc',
    desc: 'Theo dõi đơn thuốc đã ký và nhận thuốc tại quầy dược.',
    icon: CheckCircle2,
  },
] as const;

function iconForDepartment(name: string) {
  const n = name.toLowerCase();
  if (n.includes('tim')) return HeartPulse;
  if (n.includes('nhi') || n.includes('sản')) return Baby;
  if (n.includes('da liễu') || n.includes('thẩm')) return Sparkles;
  if (n.includes('hô hấp') || n.includes('tai mũi họng') || n.includes('phổi'))
    return Wind;
  if (n.includes('mắt') || n.includes('nhãn')) return Eye;
  if (n.includes('thần kinh') || n.includes('tâm')) return Brain;
  if (n.includes('ngoại') || n.includes('xương') || n.includes('cơ'))
    return Activity;
  if (n.includes('xét nghiệm') || n.includes('lab')) return FlaskConical;
  return Stethoscope;
}

function initialsOf(name: string) {
  const cleaned = name
    .replace(/^(BS\.?|PGS\.?|GS\.?|ThS\.?|TS\.?|CK[I12]+\.?)\s*/gi, '')
    .trim();
  const parts = cleaned.split(/\s+/).filter(Boolean);
  if (parts.length === 0) return 'BS';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function parseDateParts(value: unknown) {
  if (typeof value !== 'string') return null;
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return null;
  const weekday = new Intl.DateTimeFormat('vi-VN', {
    weekday: 'long',
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(date);
  const day = new Intl.DateTimeFormat('vi-VN', {
    day: '2-digit',
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(date);
  const month = new Intl.DateTimeFormat('vi-VN', {
    month: '2-digit',
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(date);
  return { weekday, day, month: `Thg ${month}` };
}

type FeaturedDoctor = Doctor & {
  departmentName: string;
  accent: (typeof specialtyAccents)[number];
};

export function PatientHome({
  patientApi,
  appointmentApi,
  catalogApi,
}: {
  patientApi?: PatientApi;
  appointmentApi?: AppointmentApi;
  catalogApi?: Pick<CatalogApi, 'departments'> &
    Partial<Pick<CatalogApi, 'doctors'>>;
}) {
  const navigate = useNavigate();
  const [upcoming, setUpcoming] = useState<
    (AppointmentSummary & { patientName: string }) | null
  >();
  const [error, setError] = useState<unknown>();
  const [departments, setDepartments] = useState<Department[]>([]);
  const [featuredDoctors, setFeaturedDoctors] = useState<FeaturedDoctor[]>([]);
  const [quickDeptId, setQuickDeptId] = useState('');

  useEffect(() => {
    if (!catalogApi) return;
    const controller = new AbortController();
    catalogApi
      .departments(controller.signal)
      .then(async (list) => {
        if (controller.signal.aborted || !Array.isArray(list)) return;
        const activeDepts = list.filter((d) => d.status !== 'INACTIVE');
        const visibleDepts = activeDepts.slice(0, 6);
        setDepartments(visibleDepts);

        if (!catalogApi.doctors || visibleDepts.length === 0) return;
        const results = await Promise.all(
          visibleDepts.slice(0, 4).map(async (dept, idx) => {
            try {
              const page = await catalogApi.doctors!(
                dept.id,
                1,
                controller.signal,
              );
              const items = Array.isArray(page?.items) ? page.items : [];
              return items
                .filter((doc) => doc.status !== 'INACTIVE')
                .slice(0, 2)
                .map((doc) => ({
                  ...doc,
                  departmentName: dept.name,
                  accent: specialtyAccents[idx % specialtyAccents.length],
                }));
            } catch {
              return [] as FeaturedDoctor[];
            }
          }),
        );
        if (controller.signal.aborted) return;
        const seen = new Set<string>();
        const merged: FeaturedDoctor[] = [];
        for (const doc of results.flat()) {
          if (seen.has(doc.id)) continue;
          seen.add(doc.id);
          merged.push(doc);
          if (merged.length >= 4) break;
        }
        setFeaturedDoctors(merged);
      })
      .catch(() => {
        // Optional catalog showcase must never block Patient Home.
      });
    return () => controller.abort();
  }, [catalogApi]);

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

  function handleQuickBook(event: React.FormEvent) {
    event.preventDefault();
    const query = quickDeptId
      ? '?' + new URLSearchParams({ departmentId: quickDeptId }).toString()
      : '';
    navigate('/patient/appointments/new' + query);
  }

  const upcomingDate = upcoming
    ? parseDateParts(upcoming.appointment?.startAt)
    : null;

  return (
    <div className="page-content quan-workflow patient-home-v2">
      {/* 1. Editorial Spotlight Hero + Floating Quick-Book Bar */}
      <div className="home-hero-stage">
        <section
          className="home-hero-v2"
          aria-label="Cổng dịch vụ bệnh nhân HQH Care"
        >
          <div className="home-hero-glow" aria-hidden="true" />
          <div className="home-hero-copy">
            <p className="home-hero-badge">
              <HeartPulse size={14} aria-hidden="true" />
              <span>HQH CARE · CHĂM SÓC SỨC KHỎE NGOẠI TRÚ</span>
            </p>
            <h1>
              Chăm sóc sức khỏe chủ động cùng{' '}
              <span className="home-hero-brand">HQH Care</span>
            </h1>
            <p className="home-hero-desc">
              Đặt lịch khám, theo dõi hồ sơ, nhận kết quả xét nghiệm và tư vấn
              sức khỏe thông minh – tất cả trong một nền tảng y tế hiện đại.
            </p>
            <div className="home-hero-actions">
              <Link
                to="/patient/appointments/new"
                className="hqh-btn hqh-btn--primary hqh-btn--lg"
              >
                <CalendarPlus size={18} aria-hidden="true" />
                <span>Đặt lịch khám ngay</span>
                <ArrowRight size={16} aria-hidden="true" />
              </Link>
              <button
                type="button"
                className="hqh-btn hqh-btn--secondary hqh-btn--lg home-ai-btn"
                onClick={openAssistant}
              >
                <Sparkles size={16} aria-hidden="true" />
                <span>Chưa biết chọn chuyên khoa? Hỏi trợ lý AI</span>
              </button>
            </div>
            <div className="home-hero-trust" aria-label="Cam kết dịch vụ">
              <span>
                <ShieldCheck size={15} aria-hidden="true" />
                Hồ sơ y tế bảo mật
              </span>
              <span>
                <Clock size={15} aria-hidden="true" />
                Chọn khung giờ trực tuyến
              </span>
              <span>
                <Sparkles size={15} aria-hidden="true" />
                Trợ lý AI gợi ý chuyên khoa 24/7
              </span>
            </div>
          </div>

          <div className="home-hero-visual" aria-hidden="true">
            <img
              src="/images/hqh/hero-doctors.jpg"
              alt=""
              className="home-hero-photo"
            />
            <div className="home-hero-float-chip home-hero-float-top">
              <span className="home-float-icon is-ai">
                <Sparkles size={17} />
              </span>
              <div>
                <strong>Trợ lý AI 24/7</strong>
                <span>Gợi ý đúng chuyên khoa</span>
              </div>
            </div>
            <div className="home-hero-float-chip home-hero-float-bottom">
              <span className="home-float-icon">
                <CalendarDays size={18} />
              </span>
              <div>
                <strong>Khám nhanh</strong>
                <span>Chủ động chọn khung giờ</span>
              </div>
            </div>
          </div>
        </section>

        {/* Floating Quick-Book Bar overlapping Hero */}
        <form
          className="home-quickbook-bar"
          onSubmit={handleQuickBook}
          aria-label="Đặt lịch nhanh theo chuyên khoa"
        >
          <div className="home-quickbook-field">
            <span className="home-quickbook-icon" aria-hidden="true">
              <Search size={18} />
            </span>
            <label htmlFor="home-quick-dept" className="home-quickbook-label">
              <span>Tìm nhanh chuyên khoa</span>
              <select
                id="home-quick-dept"
                value={quickDeptId}
                onChange={(e) => setQuickDeptId(e.target.value)}
              >
                <option value="">Tất cả chuyên khoa khám ngoại trú</option>
                {departments.map((dept) => (
                  <option key={dept.id} value={dept.id}>
                    {dept.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="home-quickbook-actions">
            <button
              type="submit"
              className="hqh-btn hqh-btn--primary hqh-btn--md"
            >
              <span>Tìm khung giờ trống</span>
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
        </form>
      </div>

      {/* 2. Quick Access Action Strip (all 8 real patient services) */}
      <nav className="home-quick-grid" aria-label="Tiện ích bệnh nhân">
        {quickActions.map((item) => {
          const Icon = item.icon;
          return (
            <Link
              key={item.to}
              to={item.to}
              className="home-quick-card"
              data-accent={item.accent}
            >
              <span className="home-quick-icon" aria-hidden="true">
                <Icon size={20} />
              </span>
              <div className="home-quick-copy">
                <strong>{item.title}</strong>
                <span>{item.subtitle}</span>
              </div>
              <ChevronRight
                size={16}
                className="home-quick-chevron"
                aria-hidden="true"
              />
            </Link>
          );
        })}
      </nav>

      {/* 3. Two-Column Dashboard: Real Upcoming Appointment + Deep Emerald AI Card */}
      <div className="home-dashboard-grid">
        <section
          className="hqh-card home-upcoming-panel"
          aria-label="Lịch khám sắp tới"
        >
          <div className="home-panel-head">
            <div>
              <span className="home-section-kicker">LỊCH HẸN CỦA BẠN</span>
              <h2>Lịch khám sắp tới</h2>
            </div>
            <Link to="/patient/appointments" className="home-panel-link">
              Xem tất cả →
            </Link>
          </div>

          {!patientApi ? (
            <div className="home-upcoming-empty">
              <span className="home-empty-emblem" aria-hidden="true">
                <CalendarDays size={24} />
              </span>
              <div className="home-upcoming-empty-copy">
                <h3>Theo dõi lịch khám &amp; hồ sơ mọi lúc</h3>
                <p>
                  Đăng nhập tài khoản bệnh nhân để xem lịch hẹn gần nhất, kết
                  quả xét nghiệm và biên nhận viện phí đồng bộ trên Web &amp;
                  Android.
                </p>
              </div>
              <Link to="/login" className="hqh-btn hqh-btn--primary">
                Đăng nhập ngay
              </Link>
            </div>
          ) : error != null ? (
            <ErrorPanel error={error} />
          ) : upcoming === undefined ? (
            <div
              role="status"
              aria-label="Đang tải lịch khám"
              className="home-upcoming-skeleton"
            >
              <Skeleton width={76} height={84} />
              <div className="home-skeleton-lines">
                <Skeleton width="55%" height={18} />
                <Skeleton width="78%" height={14} />
                <Skeleton width="42%" height={14} />
              </div>
            </div>
          ) : upcoming ? (
            <div className="home-ticket-row">
              {upcomingDate && (
                <div className="home-date-tile" aria-hidden="true">
                  <span className="home-date-weekday">
                    {upcomingDate.weekday}
                  </span>
                  <strong>{upcomingDate.day}</strong>
                  <span className="home-date-month">{upcomingDate.month}</span>
                </div>
              )}

              <div className="home-ticket-info">
                <div className="home-ticket-top">
                  <strong>{upcoming.patientName}</strong>
                  <span
                    className="home-status-pill"
                    data-tone={appointmentTone(upcoming.state)}
                  >
                    {appointmentLabels[upcoming.state] ?? upcoming.state}
                  </span>
                </div>

                <div className="home-ticket-meta">
                  <span>
                    <Clock size={14} aria-hidden="true" />
                    {formatAppointmentClock(upcoming.appointment?.startAt) ||
                      formatAppointmentTime(upcoming.appointment?.startAt)}
                  </span>
                  {typeof upcoming.appointment?.room === 'string' &&
                    upcoming.appointment.room && (
                      <span>
                        Phòng <b>{upcoming.appointment.room}</b>
                      </span>
                    )}
                  <span>Mã {shortAppointmentId(upcoming.appointmentId)}</span>
                </div>

                <div className="home-ticket-actions">
                  <Link
                    to={
                      '/patient/appointments/' +
                      encodeURIComponent(upcoming.appointmentId)
                    }
                    className="hqh-btn hqh-btn--primary hqh-btn--sm"
                  >
                    Xem chi tiết
                  </Link>
                  <Link
                    to={
                      '/patient/appointments/' +
                      encodeURIComponent(upcoming.appointmentId) +
                      '/reschedule'
                    }
                    className="hqh-btn hqh-btn--secondary hqh-btn--sm"
                  >
                    Đổi lịch
                  </Link>
                </div>
              </div>
            </div>
          ) : (
            <div className="home-upcoming-empty">
              <span className="home-empty-emblem" aria-hidden="true">
                <CalendarPlus size={24} />
              </span>
              <div className="home-upcoming-empty-copy">
                <h3>Chưa có lịch khám sắp tới</h3>
                <p>
                  Chọn chuyên khoa, bác sĩ và khung giờ trống phù hợp để đặt
                  lịch khám trực tuyến không cần chờ đợi.
                </p>
              </div>
              <Link
                to="/patient/appointments/new"
                className="hqh-btn hqh-btn--primary"
              >
                Đặt lịch khám ngay
              </Link>
            </div>
          )}
        </section>

        <section
          className="home-ai-banner home-ai-banner--dark"
          aria-label="Tư vấn sức khỏe với AI"
        >
          <div className="home-ai-copy">
            <span className="home-ai-pill">
              <Sparkles size={13} aria-hidden="true" />
              <span>Trợ lý thông minh 24/7</span>
            </span>
            <h2>Tư vấn sức khỏe với AI</h2>
            <p>
              Mô tả triệu chứng để nhận gợi ý chuyên khoa phù hợp và chuyển
              thẳng sang khung giờ khám còn trống.
            </p>
            <div className="home-ai-prompts" aria-label="Câu hỏi gợi ý">
              {aiSamplePrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="home-ai-prompt-chip"
                  onClick={openAssistant}
                >
                  {prompt}
                </button>
              ))}
            </div>
            <div className="home-ai-footer">
              <button
                type="button"
                className="hqh-btn home-ai-cta-btn"
                onClick={openAssistant}
              >
                <span>Bắt đầu chat</span>
                <ArrowRight size={15} aria-hidden="true" />
              </button>
              <a href="tel:19007178" className="home-hotline-link">
                <PhoneCall size={14} aria-hidden="true" />
                <span>Tổng đài 1900 7178</span>
              </a>
            </div>
          </div>
          <div className="home-ai-emblem" aria-hidden="true">
            <Bot size={44} />
          </div>
        </section>
      </div>

      {/* 4. Real Specialties Showcase with Per-Specialty Icons */}
      {departments.length > 0 && (
        <section
          className="hqh-card home-specialties-panel"
          aria-label="Chuyên khoa nổi bật"
        >
          <div className="home-panel-head">
            <div>
              <span className="home-section-kicker">DANH MỤC CHUYÊN KHOA</span>
              <h2>Chuyên khoa nổi bật</h2>
            </div>
            <Link to="/patient/appointments/new" className="home-panel-link">
              Xem tất cả →
            </Link>
          </div>
          <div className="home-specialties-grid">
            {departments.map((dept, index) => {
              const DeptIcon = iconForDepartment(dept.name);
              return (
                <Link
                  key={dept.id}
                  to={
                    '/patient/appointments/new?' +
                    new URLSearchParams({ departmentId: dept.id }).toString()
                  }
                  className="home-specialty-card"
                  data-accent={
                    specialtyAccents[index % specialtyAccents.length]
                  }
                >
                  <span className="home-specialty-icon" aria-hidden="true">
                    <DeptIcon size={21} />
                  </span>
                  <strong>{dept.name}</strong>
                  <span className="home-specialty-cta" aria-hidden="true">
                    Đặt khám <ArrowRight size={13} />
                  </span>
                </Link>
              );
            })}
          </div>
        </section>
      )}

      {/* 5. Featured Doctors from Real Catalog API */}
      {featuredDoctors.length > 0 && (
        <section
          className="hqh-card home-doctors-panel"
          aria-label="Đội ngũ bác sĩ"
        >
          <div className="home-panel-head">
            <div>
              <span className="home-section-kicker">ĐỘI NGŨ CHUYÊN MÔN</span>
              <h2>Bác sĩ đang tiếp nhận khám</h2>
            </div>
            <Link to="/patient/appointments/new" className="home-panel-link">
              Chọn bác sĩ khác →
            </Link>
          </div>
          <div className="home-doctors-grid">
            {featuredDoctors.map((doc) => (
              <article
                key={doc.id}
                className="home-doctor-card"
                data-accent={doc.accent}
              >
                <div className="home-doctor-top">
                  <span className="home-doctor-avatar" aria-hidden="true">
                    {initialsOf(doc.displayName)}
                  </span>
                  <div className="home-doctor-meta">
                    <strong>{doc.displayName}</strong>
                    <span>{doc.departmentName}</span>
                  </div>
                </div>
                <Link
                  to={
                    '/patient/appointments/new?' +
                    new URLSearchParams({
                      departmentId: doc.departmentId,
                      doctorId: doc.id,
                    }).toString()
                  }
                  className="home-doctor-book-link"
                >
                  <span>Đặt lịch khám</span>
                  <ArrowRight size={14} aria-hidden="true" />
                </Link>
              </article>
            ))}
          </div>
        </section>
      )}

      {/* 6. 4-Step Care Journey Strip */}
      <section
        className="hqh-card home-journey-panel"
        aria-label="Quy trình khám bệnh tại HQH Care"
      >
        <div className="home-panel-head">
          <div>
            <span className="home-section-kicker">TRẢI NGHIỆM LIỀN MẠCH</span>
            <h2>Quy trình khám 4 bước không chờ đợi</h2>
          </div>
          <Link to="/patient/appointments/new" className="home-panel-link">
            Bắt đầu đặt lịch →
          </Link>
        </div>
        <ol className="home-journey-grid">
          {careJourneySteps.map((item) => {
            const StepIcon = item.icon;
            return (
              <li key={item.step} className="home-journey-step">
                <div className="home-journey-head">
                  <span className="home-journey-num">{item.step}</span>
                  <span className="home-journey-icon" aria-hidden="true">
                    <StepIcon size={18} />
                  </span>
                </div>
                <strong>{item.title}</strong>
                <p>{item.desc}</p>
              </li>
            );
          })}
        </ol>
      </section>
    </div>
  );
}
