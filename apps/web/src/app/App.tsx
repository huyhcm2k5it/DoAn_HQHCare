import { PatientChat } from './PatientChat';
import { bookingTarget } from './bookingTarget';
import { useNavigate } from 'react-router-dom';
import { useEffect, useMemo, useState } from 'react';
import {
  BrowserRouter,
  Link,
  NavLink,
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
  useParams,
} from 'react-router-dom';
import {
  House,
  Menu,
  CalendarPlus,
  CalendarDays,
  CalendarClock,
  ContactRound,
  FileHeart,
  Pill,
  Bell,
  Stethoscope,
  ClipboardList,
  FlaskConical,
  Receipt,
  LayoutDashboard,
  ShieldAlert,
  FileQuestion,
  AlertTriangle,
  Tag,
  ShieldCheck,
  FileSearch,
  BarChart3,
  PhoneCall,
} from 'lucide-react';
import {
  createPatientApi,
  getFullPatientProfile,
} from '../features/patient/api';
import type { PatientApi } from '../features/patient/types';
import { ProfileList } from '../features/patient/pages/ProfileList';
import { ProfileDetail } from '../features/patient/pages/ProfileDetail';
import { ProfileForm } from '../features/patient/pages/ProfileForm';
import { PatientHome } from '../features/patient/pages/PatientHome';
import { createAppointmentApi } from '../features/appointment/api';
import type { AppointmentApi } from '../features/appointment/types';
import { AvailableSlots } from '../features/appointment/pages/AvailableSlots';
import { BookingReview } from '../features/appointment/pages/BookingReview';
import { MyAppointments } from '../features/appointment/pages/MyAppointments';
import { AppointmentDetail } from '../features/appointment/pages/AppointmentDetail';
import { ReceptionQueue } from '../features/appointment/pages/ReceptionQueue';
import { ScheduleAdmin } from '../features/appointment/pages/ScheduleAdmin';
import { AdminLayout } from '../features/admin/AdminLayout';
import {
  AdminStaff,
  AdminAudit,
  AdminReports,
} from '../features/admin/AdminPages';
import { createAdminApi } from '../features/admin/api';
import { AdminSummary } from '../features/appointment/pages/AdminSummary';
import { createCatalogApi } from '../features/catalog/api';
import type { CatalogApi } from '../features/catalog/types';
import { createClinicalApi } from '../features/clinical/api';
import { ClinicalRoute } from '../features/clinical/ClinicalRoute';
import { PatientRecordsRoute } from '../features/clinical/PatientRecordsRoute';
import type { ClinicalApi } from '../features/clinical/types';
import { createDiagnosticApi } from '../features/diagnostic/api';
import { DiagnosticFeature } from '../features/diagnostic/DiagnosticFeature';
import type { DiagnosticApi } from '../features/diagnostic/types';
import { createPharmacyApi } from '../features/pharmacy/api';
import type { PharmacyApi } from '../features/pharmacy/types';
import { createBillingApi } from '../features/billing/api';
import type { BillingApi } from '../features/billing/types';
import { BillingReturnPage } from '../features/billing/BillingReturnPage';
import { CashierPage } from '../features/billing/CashierPage';
import { PatientBillingPage } from '../features/billing/PatientBillingPage';
import { createNotificationApi } from '../features/notification/api';
import {
  NotificationProvider,
  NotificationBell,
} from '../features/notification/NotificationProvider';
import { NotificationsPage } from '../features/notification/NotificationsPage';
import { StockPage } from '../features/pharmacy/pages/StockPage';
import { PrescriptionQueue } from '../features/pharmacy/pages/PrescriptionQueue';
import { PrescriptionDetail } from '../features/pharmacy/pages/PrescriptionDetail';
import { PatientMedicationStatus } from '../features/pharmacy/pages/PatientMedicationStatus';
import {
  withAuthRedirect,
  getWebRuntime,
  subscribeWebRuntime,
  logoutUser,
} from './runtime';
import type { WebRuntime } from './runtime';
import { LoginPage } from '../features/identity/LoginPage';
import { PriceVersionsPage } from '../features/catalog/PriceVersionsPage';
import { homeForSession } from './sessionHome';
export { homeForSession } from './sessionHome';
import './app.css';
import './quan-workflow.css';
import './quan-redesign.css';
import { RegisterPage } from '../features/identity/RegisterPage';
import { VerifyOtpPage } from '../features/identity/VerifyOtpPage';
import { ForgotPasswordPage } from '../features/identity/ForgotPasswordPage';
import { ResetPasswordPage } from '../features/identity/ResetPasswordPage';
import { ChangePasswordPage } from '../features/identity/ChangePasswordPage';
import { AccountMenu } from '../features/identity/AccountMenu';
import { WorkspaceSwitcher } from './WorkspaceSwitcher';
import { createIdentityAdminApi } from '../features/identity/adminApi';
import { StaffPermissionsPage } from '../features/identity/StaffPermissionsPage';
import { AuditPage } from '../features/identity/AuditPage';
import { BillingReportPage } from '../features/billing/BillingReportPage';
import './workflow-clarity.css';

const noAdapter = async (): Promise<Response> => {
  throw new Error(
    'Shared API/session adapter của Hưng chưa được nạp vào web shell.',
  );
};

function MedicalCross() {
  return <img src="/images/hqh/imgCross.svg" alt="" width="20" height="20" />;
}

function formatCurrentDateVi() {
  const days = [
    'Chủ Nhật',
    'Thứ Hai',
    'Thứ Ba',
    'Thứ Tư',
    'Thứ Năm',
    'Thứ Sáu',
    'Thứ Bảy',
  ];
  const now = new Date();
  const dayName = days[now.getDay()];
  const date = String(now.getDate()).padStart(2, '0');
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const year = now.getFullYear();
  return `${dayName}, ${date}/${month}/${year}`;
}

export function AppLayout({
  session,
  transport,
}: {
  session?: WebRuntime['session'];
  transport: WebRuntime['transport'];
}) {
  const notificationApi = useMemo(
    () => createNotificationApi(transport),
    [transport],
  );
  return (
    <NotificationProvider
      key={session?.userId || 'public'}
      api={notificationApi}
      userId={session?.userId}
    >
      <AppLayoutContent session={session} transport={transport} />
    </NotificationProvider>
  );
}

function AppLayoutContent({
  session,
  transport,
}: {
  session?: WebRuntime['session'];
  transport: WebRuntime['transport'];
}) {
  const location = useLocation();
  const pathname = location.pathname;
  const navigateToBooking = useNavigate();
  const adminWorkspace =
    [
      '/staff/summary',
      '/staff/prices',
      '/staff/schedules',
      '/staff/permissions',
      '/staff/audit',
      '/staff/reports',
    ].includes(pathname) &&
    session?.actorType === 'STAFF' &&
    session.capabilities.includes('ADMIN');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  useEffect(
    () => setMobileMenuOpen(false),
    [location.pathname, location.search],
  );
  const search = location.search;
  // These sibling routes are views of the same Huy workspace. Remounting the
  // outlet for each pathname discards names, filters and already loaded visits.
  const workspace = ['/doctor/clinical', '/doctor/treatment'].includes(pathname)
    ? 'doctor-care'
    : ['/patient/lab-results', '/patient/medical-records'].includes(pathname)
      ? 'patient-records'
      : pathname;
  const userId = session?.userId;
  const actorType = session?.actorType;
  const [unmappedDoctor, setUnmappedDoctor] = useState<string>();
  const [doctorProfile, setDoctorProfile] = useState<{
    userId: string;
    name: string;
  }>();
  const [patientDisplayName, setPatientDisplayName] = useState<{
    userId: string;
    name: string;
  }>();
  useEffect(() => {
    setDoctorProfile(undefined);
    setUnmappedDoctor(undefined);
    if (!userId || actorType !== 'DOCTOR') return;
    const controller = new AbortController();
    transport('/api/v1/catalog/me', {
      signal: controller.signal,
      cache: 'no-store',
    })
      .then(async (response) => {
        if (!response.ok) return;
        const body = await response.json();
        if (!controller.signal.aborted && body?.data === null)
          setUnmappedDoctor(userId);
        const name = body?.data?.displayName;
        if (
          !controller.signal.aborted &&
          typeof name === 'string' &&
          name.trim()
        )
          setDoctorProfile({ userId, name: name.trim() });
      })
      .catch(() => {
        // A missing profile must not block the care workspace.
      });
    return () => controller.abort();
  }, [userId, actorType, transport]);
  useEffect(() => {
    setPatientDisplayName(undefined);
    if (!userId || actorType !== 'PATIENT') return;
    const controller = new AbortController();
    transport('/api/v1/patients?page=1&limit=20', {
      signal: controller.signal,
      cache: 'no-store',
    })
      .then(async (response) => {
        if (!response.ok) return;
        const body = await response.json();
        const items: Array<{
          fullName?: unknown;
          relation?: unknown;
          active?: unknown;
        }> = Array.isArray(body?.data?.items)
          ? body.data.items
          : Array.isArray(body?.items)
            ? body.items
            : [];
        const active = items.filter((item) => item.active !== false);
        const primary =
          active.find((item) => item.relation === 'SELF') ?? active[0];
        const name = primary?.fullName;
        if (
          !controller.signal.aborted &&
          typeof name === 'string' &&
          name.trim()
        ) {
          setPatientDisplayName({ userId, name: name.trim() });
        }
      })
      .catch(() => {
        // Fallback cleanly to account identifier when patient profile is unavailable.
      });
    return () => controller.abort();
  }, [userId, actorType, transport]);
  const accountName =
    actorType === 'DOCTOR'
      ? doctorProfile && doctorProfile.userId === userId
        ? doctorProfile.name
        : 'Bác sĩ'
      : actorType === 'PATIENT' &&
          patientDisplayName &&
          patientDisplayName.userId === userId
        ? patientDisplayName.name
        : userId
          ? `Người dùng #${userId.slice(-6)}`
          : 'Chưa đăng nhập';
  const doctorVisitId = new URLSearchParams(search).get('visitId');
  const doctorVisitQuery =
    pathname.startsWith('/doctor/') && doctorVisitId
      ? '?' + new URLSearchParams({ visitId: doctorVisitId }).toString()
      : '';
  const workspaceLabel: Record<string, string> = {
    '/': 'Trang chủ bệnh nhân',
    '/patient/home': 'Trang chủ bệnh nhân',
    '/patient/appointments/new': 'Đặt lịch khám',
    '/patient/appointments/review': 'Xác nhận & thanh toán',
    '/patient/appointments': 'Lịch khám của tôi',
    '/patient/profiles': 'Hồ sơ sức khỏe',
    '/patient/medications': 'Trạng thái cấp thuốc',
    '/notifications': 'Thông báo',
    '/doctor/clinical': 'Bác sĩ / Bàn khám',
    '/doctor/treatment': 'Bác sĩ / Chỉ định & kê đơn',
    '/staff/diagnostic': 'Xét nghiệm / Hàng chờ & kết quả',
    '/staff/prices': 'Quản trị / Phiên bản giá',
    '/staff/permissions': 'Quản trị / Nhân viên và phân quyền',
    '/staff/audit': 'Quản trị / Nhật ký kiểm toán',
    '/staff/reports': 'Quản trị / Báo cáo theo asOf',
    '/staff/summary': 'Quản trị / Tổng quan bệnh viện',
    '/staff/schedules': 'Quản trị / Ca khám',
    '/staff/admin/staff': 'Quản trị / Nhân viên & quyền',
    '/staff/admin/audit': 'Quản trị / Nhật ký thao tác',
    '/staff/admin/reports': 'Quản trị / Báo cáo thu–hoàn',
    '/staff/pharmacy': 'Quầy dược / Cấp phát thuốc',
    '/staff/pharmacy/stock': 'Quầy dược / Kho thuốc',
    '/staff/cashier': 'Thu ngân / Viện phí',
    '/billing/return': 'Thanh toán / Kết quả giao dịch',
    '/patient/billing': 'Hồ sơ sức khỏe / Viện phí & biên nhận',
    '/patient/lab-results': 'Hồ sơ sức khỏe / Kết quả xét nghiệm',
    '/patient/medical-records': 'Hồ sơ sức khỏe / Đơn thuốc đã ký',
  };

  const isHomeActive = pathname === '/' || pathname === '/patient/home';
  const isBookingActive =
    pathname.startsWith('/patient/appointments/new') ||
    pathname.startsWith('/patient/appointments/review');
  const isMyAppointmentsActive =
    (pathname === '/patient/appointments' ||
      (/^\/patient\/appointments\/[^/]+$/.test(pathname) &&
        !pathname.includes('/new') &&
        !pathname.includes('/review'))) &&
    !search.includes('tab=lab') &&
    !search.includes('tab=prescription');
  const isProfileActive = pathname.startsWith('/patient/profiles');
  const isLabResultsActive =
    pathname === '/patient/lab-results' ||
    (pathname.startsWith('/patient/appointments/') &&
      search.includes('tab=lab'));
  const isPrescriptionActive =
    pathname.startsWith('/patient/medical-records') ||
    pathname.startsWith('/patient/prescriptions') ||
    (pathname.startsWith('/patient/appointments/') &&
      search.includes('tab=prescription'));

  const roleCaption =
    session?.actorType === 'DOCTOR'
      ? 'Bác sĩ điều trị'
      : session?.actorType === 'STAFF'
        ? 'Nhân viên y tế'
        : 'Tài khoản bệnh nhân';

  const sidebarCategory =
    session?.actorType === 'DOCTOR'
      ? 'CỔNG BÁC SĨ'
      : adminWorkspace
        ? 'QUẢN TRỊ HỆ THỐNG'
        : session?.actorType === 'STAFF'
          ? 'CỔNG NHÂN VIÊN'
          : 'CỔNG BỆNH NHÂN';

  const hasOperationalCapability =
    session?.actorType === 'STAFF' &&
    session.capabilities.some((c) =>
      ['RECEPTION', 'CASHIER', 'PHARMACY', 'LAB_TECH', 'LAB_REVIEW'].includes(
        c,
      ),
    );
  const showAdminSidebar =
    session?.actorType === 'STAFF' &&
    session.capabilities.includes('ADMIN') &&
    (adminWorkspace || !hasOperationalCapability);

  return (
    <div
      className={
        'app-shell' +
        (!session || session.actorType === 'PATIENT'
          ? ' patient-shell'
          : session.actorType === 'DOCTOR'
            ? ' doctor-shell'
            : session.actorType === 'STAFF' && !adminWorkspace
              ? ' staff-shell'
              : '') +
        (adminWorkspace ? ' admin-shell' : '') +
        (mobileMenuOpen ? ' mobile-menu-open' : '')
      }
    >
      <aside className="app-sidebar" aria-label="Điều hướng">
        <Link className="brand-section" to={homeForSession(session)}>
          <div className="brand-logo-icon" aria-hidden="true">
            <MedicalCross />
          </div>
          <span className="brand-title">HQH CARE</span>
        </Link>

        <button
          type="button"
          className="mobile-menu-toggle"
          aria-expanded={mobileMenuOpen}
          aria-controls="main-navigation"
          onClick={() => setMobileMenuOpen((x) => !x)}
        >
          <Menu size={18} aria-hidden="true" />
          <span>{mobileMenuOpen ? 'Đóng' : 'Menu'}</span>
        </button>
        <p className="sidebar-caption">{sidebarCategory}</p>

        <nav
          id="main-navigation"
          className="sidebar-nav"
          aria-label={adminWorkspace ? 'Quản trị' : 'Điều hướng chính'}
          onKeyDown={(e) => {
            if (e.key === 'Escape') setMobileMenuOpen(false);
          }}
        >
          {(!session || session.actorType === 'PATIENT') && (
            <>
              <Link
                to="/patient/home"
                className={`sidebar-nav-item ${isHomeActive ? 'is-active' : ''}`}
              >
                <House className="sidebar-nav-icon" aria-hidden="true" />
                <span>Trang chủ</span>
              </Link>
              <Link
                to="/patient/appointments/new"
                className={`sidebar-nav-item ${isBookingActive ? 'is-active' : ''}`}
              >
                <CalendarPlus className="sidebar-nav-icon" aria-hidden="true" />
                <span>Đặt lịch khám</span>
              </Link>
              <Link
                to="/patient/appointments"
                className={`sidebar-nav-item ${isMyAppointmentsActive ? 'is-active' : ''}`}
              >
                <CalendarDays className="sidebar-nav-icon" aria-hidden="true" />
                <span>Lịch khám của tôi</span>
              </Link>
              <Link
                to="/patient/profiles"
                className={`sidebar-nav-item ${isProfileActive ? 'is-active' : ''}`}
              >
                <ContactRound className="sidebar-nav-icon" aria-hidden="true" />
                <span>Hồ sơ của tôi</span>
              </Link>
              <Link
                to="/patient/lab-results"
                className={`sidebar-nav-item ${isLabResultsActive ? 'is-active' : ''}`}
              >
                <FlaskConical className="sidebar-nav-icon" aria-hidden="true" />
                <span>Kết quả xét nghiệm</span>
              </Link>
              <Link
                to="/patient/medical-records"
                className={`sidebar-nav-item ${isPrescriptionActive ? 'is-active' : ''}`}
              >
                <FileHeart className="sidebar-nav-icon" aria-hidden="true" />
                <span>Đơn thuốc</span>
              </Link>
              <Link
                to="/patient/medications"
                className={`sidebar-nav-item ${pathname.startsWith('/patient/medications') ? 'is-active' : ''}`}
              >
                <Pill className="sidebar-nav-icon" aria-hidden="true" />
                <span>Trạng thái cấp thuốc</span>
              </Link>
              <Link
                to="/patient/billing"
                className={`sidebar-nav-item ${pathname.startsWith('/patient/billing') ? 'is-active' : ''}`}
              >
                <Receipt className="sidebar-nav-icon" aria-hidden="true" />
                <span>Viện phí &amp; biên nhận</span>
              </Link>
            </>
          )}

          {session?.actorType === 'DOCTOR' && (
            <NavLink
              to={'/doctor/clinical' + doctorVisitQuery}
              className={({ isActive }) =>
                `sidebar-nav-item ${isActive ? 'is-active' : ''}`
              }
            >
              <Stethoscope className="sidebar-nav-icon" />
              <span>Bàn khám bác sĩ</span>
            </NavLink>
          )}

          {session?.actorType === 'DOCTOR' && (
            <NavLink
              to={'/doctor/treatment' + doctorVisitQuery}
              className={({ isActive }) =>
                `sidebar-nav-item ${isActive ? 'is-active' : ''}`
              }
            >
              <ClipboardList className="sidebar-nav-icon" aria-hidden="true" />
              <span>Chỉ định & kê đơn</span>
            </NavLink>
          )}
          {session?.actorType === 'STAFF' && showAdminSidebar && (
            <>
              <NavLink
                to="/staff/summary"
                className={({ isActive }) =>
                  `sidebar-nav-item ${isActive ? 'is-active' : ''}`
                }
              >
                <LayoutDashboard
                  className="sidebar-nav-icon"
                  aria-hidden="true"
                />
                <span>Tổng quan</span>
              </NavLink>
              <NavLink
                to="/staff/prices"
                className={({ isActive }) =>
                  `sidebar-nav-item ${isActive ? 'is-active' : ''}`
                }
              >
                <Tag className="sidebar-nav-icon" aria-hidden="true" />
                <span>Phiên bản giá</span>
              </NavLink>
              <NavLink
                to="/staff/schedules"
                className={({ isActive }) =>
                  `sidebar-nav-item ${isActive ? 'is-active' : ''}`
                }
              >
                <CalendarClock
                  className="sidebar-nav-icon"
                  aria-hidden="true"
                />
                <span>Lịch ca</span>
              </NavLink>
              <NavLink
                to="/staff/permissions"
                className={({ isActive }) =>
                  `sidebar-nav-item ${isActive ? 'is-active' : ''}`
                }
              >
                <ShieldCheck className="sidebar-nav-icon" aria-hidden="true" />
                <span>Phân quyền</span>
              </NavLink>
              <NavLink
                to="/staff/audit"
                className={({ isActive }) =>
                  `sidebar-nav-item ${isActive ? 'is-active' : ''}`
                }
              >
                <FileSearch className="sidebar-nav-icon" aria-hidden="true" />
                <span>Nhật ký</span>
              </NavLink>
              <NavLink
                to="/staff/reports"
                className={({ isActive }) =>
                  `sidebar-nav-item ${isActive ? 'is-active' : ''}`
                }
              >
                <BarChart3 className="sidebar-nav-icon" aria-hidden="true" />
                <span>Báo cáo</span>
              </NavLink>
            </>
          )}
          {session?.actorType === 'STAFF' && !showAdminSidebar && (
            <>
              {session.capabilities.includes('RECEPTION') && (
                <NavLink
                  to="/staff/reception"
                  className={({ isActive }) =>
                    `sidebar-nav-item ${isActive ? 'is-active' : ''}`
                  }
                >
                  <ContactRound
                    className="sidebar-nav-icon"
                    aria-hidden="true"
                  />
                  <span>Quầy tiếp nhận</span>
                </NavLink>
              )}
              {session.capabilities.includes('CASHIER') && (
                <NavLink
                  to="/staff/cashier"
                  className={({ isActive }) =>
                    `sidebar-nav-item ${isActive ? 'is-active' : ''}`
                  }
                >
                  <Receipt className="sidebar-nav-icon" />
                  <span>Thu ngân & viện phí</span>
                </NavLink>
              )}
              {session.capabilities.includes('PHARMACY') && (
                <NavLink
                  to="/staff/pharmacy"
                  className={({ isActive }) =>
                    `sidebar-nav-item ${isActive ? 'is-active' : ''}`
                  }
                >
                  <Pill className="sidebar-nav-icon" aria-hidden="true" />
                  <span>Quầy dược</span>
                </NavLink>
              )}
              {session.capabilities.some(
                (c) => c === 'LAB_TECH' || c === 'LAB_REVIEW',
              ) && (
                <NavLink
                  to="/staff/diagnostic"
                  className={({ isActive }) =>
                    `sidebar-nav-item ${isActive ? 'is-active' : ''}`
                  }
                >
                  <FlaskConical className="sidebar-nav-icon" />
                  <span>Phòng xét nghiệm</span>
                </NavLink>
              )}
            </>
          )}
        </nav>

        <div className="sidebar-support-card">
          <p className="support-title">Luôn sẵn sàng hỗ trợ</p>
          <p className="support-hotline">1900 7178</p>
          <a
            href="#"
            className="support-link"
            onClick={(e) => e.preventDefault()}
          >
            Hướng dẫn sử dụng →
          </a>
        </div>

        {!session && (
          <Link to="/login" className="sidebar-logout-btn">
            Đăng nhập
          </Link>
        )}
      </aside>

      <div className="app-main-container">
        <header className="app-header">
          <span className="header-tagline" aria-label="Vị trí hiện tại">
            {workspaceLabel[pathname] ??
              (adminWorkspace
                ? 'HQH Care / Quản trị hệ thống'
                : 'Không gian sức khỏe của bạn')}
          </span>
          <div className="header-right">
            <span className="header-date">{formatCurrentDateVi()}</span>
            <NotificationBell />
            <WorkspaceSwitcher
              key={location.key}
              session={session}
              adminWorkspace={adminWorkspace}
            />
            <AccountMenu
              key={pathname}
              session={session}
              displayName={accountName}
              roleCaption={adminWorkspace ? 'Quản trị hệ thống' : roleCaption}
            />
          </div>
        </header>

        <main className="app-content">
          {actorType === 'DOCTOR' && userId && unmappedDoctor === userId && (
            <div role="alert" className="shell-warning-banner">
              <AlertTriangle size={20} aria-hidden="true" />
              <span>
                Tài khoản chưa liên kết với hồ sơ bác sĩ trong danh mục. Vui
                lòng liên hệ quản trị viên để xác minh khoa và liên kết hồ sơ
                trước khi nhận lượt khám hoặc kê đơn.
              </span>
            </div>
          )}
          <div
            key={[session?.userId, session?.actorType, workspace].join(':')}
            className="page-transition-enter"
          >
            <Outlet />
          </div>
        </main>

        <PatientChat
          session={session}
          transport={transport}
          onHandoff={(card) => {
            const target = bookingTarget(card, session?.userId);
            if (target) navigateToBooking(target.url, { state: target.state });
          }}
        />
        <footer
          className={
            'app-footer' +
            (!session || session.actorType === 'PATIENT'
              ? ' patient-footer'
              : '')
          }
        >
          {!session || session.actorType === 'PATIENT' ? (
            <div className="patient-footer-inner">
              <div className="patient-footer-grid">
                <div className="patient-footer-brand">
                  <Link className="patient-footer-logo" to="/patient/home">
                    <span className="brand-logo-icon" aria-hidden="true">
                      <MedicalCross />
                    </span>
                    <span className="brand-title">HQH CARE</span>
                  </Link>
                  <p>
                    Nền tảng chăm sóc sức khỏe ngoại trú tích hợp đặt lịch khám,
                    hồ sơ bệnh án điện tử, xét nghiệm và cấp phát thuốc đồng bộ.
                  </p>
                  <a className="patient-footer-hotline" href="tel:19007178">
                    <PhoneCall size={14} aria-hidden="true" />
                    <span>Tổng đài hỗ trợ: 1900 7178</span>
                  </a>
                </div>

                <div className="patient-footer-col">
                  <h3>Dịch vụ bệnh nhân</h3>
                  <Link to="/patient/appointments/new">Đặt lịch khám</Link>
                  <Link to="/patient/appointments">Lịch khám của tôi</Link>
                  <Link to="/patient/profiles">Hồ sơ sức khỏe</Link>
                  <Link to="/patient/lab-results">Kết quả xét nghiệm</Link>
                </div>

                <div className="patient-footer-col">
                  <h3>Điều trị &amp; viện phí</h3>
                  <Link to="/patient/medical-records">Đơn thuốc đã ký</Link>
                  <Link to="/patient/medications">Trạng thái cấp thuốc</Link>
                  <Link to="/patient/billing">Viện phí &amp; biên nhận</Link>
                  <Link to="/notifications">Thông báo</Link>
                </div>

                <div className="patient-footer-col">
                  <h3>Giờ tiếp nhận khám</h3>
                  <p>Thứ 2 – Thứ 7 · 07:00 – 17:00</p>
                  <p>Trợ lý AI gợi ý chuyên khoa 24/7</p>
                  <p>Đồng bộ Web &amp; ứng dụng Android</p>
                </div>
              </div>

              <div className="patient-footer-bottom">
                <span>HQH Care © 2026 · Bảo mật thông tin người bệnh</span>
                <div className="patient-footer-badges">
                  <span>Chuẩn bảo mật dữ liệu y tế</span>
                  <span>Cập nhật thời gian thực</span>
                </div>
              </div>
            </div>
          ) : (
            <>
              <span>HQH Care © 2026 · Bảo mật thông tin người bệnh</span>
              {adminWorkspace && (
                <a className="ha-support" href="tel:19007178">
                  Trợ giúp · <strong>1900 7178</strong>
                </a>
              )}
            </>
          )}
        </footer>
      </div>
    </div>
  );
}

function ProfileDetailRoute({ api }: { api: PatientApi }) {
  const { patientId = '' } = useParams();
  return <ProfileDetail api={api} patientId={patientId} />;
}

function ProfileEditRoute({ api }: { api: PatientApi }) {
  const { patientId = '' } = useParams();
  const [profile, setProfile] =
    useState<Awaited<ReturnType<typeof getFullPatientProfile>>>();
  const [error, setError] = useState<unknown>();
  useEffect(() => {
    const controller = new AbortController();
    getFullPatientProfile(api, patientId, controller.signal).then(
      setProfile,
      setError,
    );
    return () => controller.abort();
  }, [api, patientId]);
  if (error)
    return (
      <section className="page-content">
        <div className="state-card state-error shell-guard-card" role="alert">
          <span className="state-icon" aria-hidden="true">
            <ShieldAlert size={20} />
          </span>
          <p>Không tải được hồ sơ.</p>
        </div>
      </section>
    );
  if (!profile)
    return (
      <section className="page-content">
        <p className="state-loading" role="status">
          <span className="state-spinner" aria-hidden="true" />
          Đang tải hồ sơ…
        </p>
      </section>
    );
  return <ProfileForm api={api} initial={profile} />;
}

function PharmacyAccess({ session }: { session?: WebRuntime['session'] }) {
  if (
    session?.actorType !== 'STAFF' ||
    !session.capabilities.includes('PHARMACY')
  )
    return (
      <section className="state-card state-error shell-guard-card" role="alert">
        <span className="state-icon" aria-hidden="true">
          <ShieldAlert size={20} />
        </span>
        <h1>Không đủ quyền</h1>
        <p>Tài khoản chưa được cấp quyền dược.</p>
      </section>
    );
  return <Outlet key={session.userId} />;
}
function PharmacyDetailRoute({ api }: { api: PharmacyApi }) {
  const { prescriptionId = '' } = useParams();
  return (
    <PrescriptionDetail
      key={prescriptionId}
      api={api}
      prescriptionId={prescriptionId}
    />
  );
}

function AdminAccess({ session }: { session?: WebRuntime['session'] }) {
  if (
    session?.actorType !== 'STAFF' ||
    !session.capabilities.includes('ADMIN')
  ) {
    return (
      <section
        className="page-content state-card state-error shell-guard-card"
        role="alert"
      >
        <span className="state-icon" aria-hidden="true">
          <ShieldAlert size={20} />
        </span>
        <h1>Không đủ quyền</h1>
        <p>Cần tài khoản nhân viên có quyền ADMIN để mở trang quản trị.</p>
      </section>
    );
  }
  return (
    <Outlet
      key={
        session.userId +
        ':' +
        (session.tokenVersion ?? '') +
        ':' +
        (session.sessionRevision ?? 0)
      }
    />
  );
}

function AppRoutes({
  patientApi,
  appointmentApi,
  catalogApi,
  clinicalApi,
  diagnosticApi,
  pharmacyApi,
  billingApi,
  transport,
  session,
}: {
  patientApi: PatientApi;
  appointmentApi: AppointmentApi;
  catalogApi: CatalogApi;
  clinicalApi: ClinicalApi;
  diagnosticApi: DiagnosticApi;
  pharmacyApi: PharmacyApi;
  billingApi: BillingApi;
  transport: WebRuntime['transport'];
  session?: WebRuntime['session'];
}) {
  const adminApi = useMemo(
    () => createAdminApi(transport, session?.lease),
    [transport, session?.lease],
  );
  const identityAdminApi = useMemo(
    () => createIdentityAdminApi(transport, session?.lease),
    [transport, session?.lease],
  );
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/register/verify" element={<VerifyOtpPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/forgot-password/reset" element={<ResetPasswordPage />} />

      <Route element={<AppLayout session={session} transport={transport} />}>
        <Route
          path="/account/password"
          element={
            session ? (
              <ChangePasswordPage
                key={session.userId}
                transport={transport}
                homePath={homeForSession(session)}
              />
            ) : (
              <Navigate to="/login" replace />
            )
          }
        />
        <Route
          path="/notifications"
          element={
            <NotificationsPage
              session={session}
              billingApi={billingApi}
              homePath={homeForSession(session)}
            />
          }
        />
        <Route
          path="/"
          element={<Navigate to={homeForSession(session)} replace />}
        />
        <Route
          path="/patient/home"
          element={
            <PatientHome
              patientApi={
                session?.actorType === 'PATIENT' ? patientApi : undefined
              }
              appointmentApi={appointmentApi}
              catalogApi={catalogApi}
            />
          }
        />
        <Route
          path="/patient/profiles"
          element={<ProfileList api={patientApi} />}
        />
        <Route
          path="/patient/profiles/new"
          element={<ProfileForm api={patientApi} />}
        />
        <Route
          path="/patient/profiles/:patientId"
          element={<ProfileDetailRoute api={patientApi} />}
        />
        <Route
          path="/patient/profiles/:patientId/edit"
          element={<ProfileEditRoute api={patientApi} />}
        />
        <Route
          path="/patient/appointments/new"
          element={
            <AvailableSlots
              viewerId={
                session?.actorType === 'PATIENT' ? session.userId : undefined
              }
              api={appointmentApi}
              catalog={catalogApi}
              patientApi={
                session?.actorType === 'PATIENT' ? patientApi : undefined
              }
            />
          }
        />
        <Route
          path="/patient/appointments/review"
          element={
            <BookingReview
              api={appointmentApi}
              billingApi={billingApi}
              mode={
                session?.actorType === 'STAFF' &&
                session.capabilities.includes('RECEPTION')
                  ? 'assisted'
                  : 'patient'
              }
            />
          }
        />
        <Route
          path="/patient/billing"
          element={
            <PatientBillingPage
              billingApi={billingApi}
              patientApi={patientApi}
              session={session}
            />
          }
        />
        <Route
          path="/billing/return"
          element={
            session?.actorType === 'PATIENT' ? (
              <BillingReturnPage api={appointmentApi} billingApi={billingApi} />
            ) : (
              <section
                className="page-content state-card state-error shell-guard-card"
                role="alert"
              >
                <span className="state-icon" aria-hidden="true">
                  <ShieldAlert size={20} />
                </span>
                <h1>Không đúng vai trò</h1>
                <p>
                  Trang xác nhận thanh toán trực tuyến chỉ dành cho tài khoản
                  bệnh nhân.
                </p>
                <div className="shell-guard-actions">
                  <Link
                    to={homeForSession(session)}
                    className="button button-secondary"
                  >
                    Về trang chính
                  </Link>
                </div>
              </section>
            )
          }
        />
        <Route
          path="/patient/appointments"
          element={
            <MyAppointments
              api={appointmentApi}
              patientApi={patientApi}
              catalog={catalogApi}
            />
          }
        />
        <Route
          path="/staff/reception"
          element={
            session?.actorType === 'STAFF' &&
            session.capabilities.includes('RECEPTION') ? (
              <ReceptionQueue
                api={appointmentApi}
                patientApi={patientApi}
                catalog={catalogApi}
              />
            ) : (
              <section
                className="page-content state-card state-error shell-guard-card"
                role="alert"
              >
                <span className="state-icon" aria-hidden="true">
                  <ShieldAlert size={20} />
                </span>
                <h1>Không đủ quyền</h1>
                <p>Cần quyền tiếp đón để mở bàn tiếp nhận.</p>
              </section>
            )
          }
        />
        <Route element={<AdminAccess session={session} />}>
          <Route
            path="/staff/schedules"
            element={
              <ScheduleAdmin api={appointmentApi} catalog={catalogApi} />
            }
          />
          <Route
            path="/staff/prices"
            element={<PriceVersionsPage api={catalogApi} session={session} />}
          />
          <Route
            path="/staff/summary"
            element={
              <AdminSummary
                api={appointmentApi}
                catalog={catalogApi}
                transport={transport}
              />
            }
          />
          <Route
            path="/staff/permissions"
            element={
              <StaffPermissionsPage
                api={identityAdminApi}
                userId={session?.userId ?? ''}
              />
            }
          />
          <Route
            path="/staff/audit"
            element={<AuditPage api={identityAdminApi} />}
          />
          <Route
            path="/staff/reports"
            element={
              <BillingReportPage
                api={billingApi}
                appointmentApi={appointmentApi}
              />
            }
          />
        </Route>
        <Route element={<AdminLayout session={session} />}>
          <Route
            path="/staff/admin/staff"
            element={<AdminStaff api={adminApi} catalog={catalogApi} />}
          />
          <Route
            path="/staff/admin/audit"
            element={<AdminAudit api={adminApi} />}
          />
          <Route
            path="/staff/admin/reports"
            element={<AdminReports api={adminApi} />}
          />
        </Route>
        <Route
          path="/staff/cashier"
          element={
            <CashierPage
              api={billingApi}
              patientApi={patientApi}
              appointmentApi={appointmentApi}
              session={session}
            />
          }
        />
        <Route element={<PharmacyAccess session={session} />}>
          <Route
            path="/staff/pharmacy"
            element={
              <PrescriptionQueue
                api={pharmacyApi}
                patientApi={patientApi}
                viewerId={session?.userId}
              />
            }
          />
          <Route
            path="/staff/pharmacy/stock"
            element={<StockPage api={pharmacyApi} />}
          />
          <Route
            path="/staff/pharmacy/stock/adjust"
            element={
              <StockPage api={pharmacyApi} catalog={catalogApi} adjust />
            }
          />
          <Route
            path="/staff/pharmacy/prescriptions"
            element={
              <PrescriptionQueue
                api={pharmacyApi}
                patientApi={patientApi}
                viewerId={session?.userId}
              />
            }
          />
          <Route
            path="/staff/pharmacy/prescriptions/:prescriptionId"
            element={
              <PrescriptionQueue
                api={pharmacyApi}
                patientApi={patientApi}
                viewerId={session?.userId}
              />
            }
          />
        </Route>
        <Route
          path="/patient/medications"
          element={
            session?.actorType === 'PATIENT' ? (
              <PatientMedicationStatus
                key={session.userId}
                api={pharmacyApi}
                patientApi={patientApi}
                clinicalApi={clinicalApi}
              />
            ) : (
              <section
                className="page-content state-card shell-guard-card"
                role="alert"
              >
                <span className="state-icon" aria-hidden="true">
                  <ShieldAlert size={20} />
                </span>
                <h1>Cần đăng nhập bệnh nhân</h1>
                <p>Vui lòng đăng nhập bằng tài khoản bệnh nhân.</p>
                <div className="shell-guard-actions">
                  <Link to="/login" className="button button-primary">
                    Đăng nhập
                  </Link>
                </div>
              </section>
            )
          }
        />
        <Route
          path="/doctor/treatment"
          element={
            <ClinicalRoute
              api={clinicalApi}
              diagnosticApi={diagnosticApi}
              patientApi={patientApi}
              session={session}
              view="treatment"
            />
          }
        />
        <Route
          path="/patient/lab-results"
          element={
            session?.actorType === 'PATIENT' ? (
              <PatientRecordsRoute
                patientApi={patientApi}
                clinicalApi={clinicalApi}
                diagnosticApi={diagnosticApi}
                kind="results"
              />
            ) : (
              <Navigate to="/login" replace />
            )
          }
        />
        <Route
          path="/patient/medical-records"
          element={
            session?.actorType === 'PATIENT' ? (
              <PatientRecordsRoute
                patientApi={patientApi}
                clinicalApi={clinicalApi}
                diagnosticApi={diagnosticApi}
                kind="records"
              />
            ) : (
              <Navigate to="/login" replace />
            )
          }
        />
        <Route
          path="/doctor/clinical"
          element={
            <ClinicalRoute
              api={clinicalApi}
              diagnosticApi={diagnosticApi}
              patientApi={patientApi}
              session={
                session
                  ? { userId: session.userId, actorType: session.actorType }
                  : undefined
              }
            />
          }
        />
        <Route
          path="/staff/diagnostic"
          element={
            <DiagnosticFeature
              api={diagnosticApi}
              patientApi={patientApi}
              session={
                session
                  ? {
                      userId: session.userId,
                      actorType: session.actorType,
                      capabilities: session.capabilities,
                    }
                  : undefined
              }
            />
          }
        />
        <Route
          path="/patient/appointments/:appointmentId"
          element={
            <AppointmentDetail
              api={appointmentApi}
              catalog={catalogApi}
              patientApi={patientApi}
              records={
                session?.actorType === 'PATIENT'
                  ? { clinical: clinicalApi, diagnostic: diagnosticApi }
                  : undefined
              }
            />
          }
        />
        <Route
          path="/patient/appointments/:appointmentId/reschedule"
          element={
            <AppointmentDetail
              api={appointmentApi}
              catalog={catalogApi}
              patientApi={patientApi}
              mode="reschedule"
            />
          }
        />
        <Route
          path="/patient/appointments/:appointmentId/cancel"
          element={
            <AppointmentDetail
              api={appointmentApi}
              catalog={catalogApi}
              patientApi={patientApi}
              mode="cancel"
            />
          }
        />
        <Route
          path="/staff/no-access"
          element={
            <section
              className="page-content state-card state-error shell-guard-card"
              role="alert"
            >
              <span className="state-icon" aria-hidden="true">
                <ShieldAlert size={20} />
              </span>
              <h1>Tài khoản chưa được cấp quyền chức năng</h1>
              <p>
                Tài khoản nhân viên của bạn hiện chưa có quyền truy cập phân hệ
                nào. Vui lòng liên hệ quản trị viên để được phân quyền.
              </p>
              <div className="shell-guard-actions">
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => void logoutUser()}
                >
                  Đăng xuất
                </button>
              </div>
            </section>
          }
        />
        <Route
          path="*"
          element={
            <section className="page-content state-card shell-guard-card">
              <span className="state-icon" aria-hidden="true">
                <FileQuestion size={20} />
              </span>
              <h1>Không tìm thấy trang</h1>
              <p>
                Đường dẫn bạn truy cập không tồn tại hoặc đã được thay đổi trong
                hệ thống.
              </p>
              <div className="shell-guard-actions">
                <Link
                  to={homeForSession(session)}
                  className="button button-primary"
                >
                  Về trang chính
                </Link>
              </div>
            </section>
          }
        />
      </Route>
    </Routes>
  );
}

export function App({ runtime: propRuntime }: { runtime?: WebRuntime } = {}) {
  const [activeRuntime, setActiveRuntime] = useState<WebRuntime>(
    propRuntime ?? getWebRuntime(),
  );

  useEffect(() => {
    if (propRuntime) {
      setActiveRuntime(propRuntime);
      return;
    }
    return subscribeWebRuntime(setActiveRuntime);
  }, [propRuntime]);

  const runtime = propRuntime ?? activeRuntime;
  const transport = runtime?.transport ?? noAdapter;
  const apiTransport = useMemo(
    () =>
      runtime
        ? withAuthRedirect(runtime.transport, runtime.onUnauthorized)
        : transport,
    [
      runtime,
      transport,
      runtime?.session?.userId,
      runtime?.session?.tokenVersion,
    ],
  );
  const patientApi = useMemo(
    () =>
      createPatientApi(apiTransport, {
        authorizationLease: runtime?.session?.lease,
      }),
    [apiTransport, runtime?.session?.lease],
  );
  const appointmentApi = useMemo(
    () => createAppointmentApi(apiTransport, runtime?.session?.lease),
    [apiTransport, runtime?.session?.lease],
  );
  const catalogApi = useMemo(
    () =>
      createCatalogApi(apiTransport, {
        authorizationLease: runtime?.session?.lease,
      }),
    [apiTransport, runtime?.session?.lease],
  );
  const clinicalApi = useMemo(
    () =>
      createClinicalApi(apiTransport, {
        authorizationLease: runtime?.session?.lease
          ? (action) => runtime.session!.lease!(action)
          : undefined,
      }),
    [apiTransport, runtime?.session?.lease],
  );
  const diagnosticApi = useMemo(
    () =>
      createDiagnosticApi(apiTransport, {
        authorizationLease: runtime?.session?.lease,
      }),
    [apiTransport, runtime?.session?.lease],
  );
  const pharmacyApi = useMemo(
    () =>
      createPharmacyApi(apiTransport, {
        authorizationLease: runtime?.session?.lease,
      }),
    [apiTransport, runtime?.session?.lease],
  );
  const billingApi = useMemo(
    () => createBillingApi(apiTransport, runtime?.session?.lease),
    [apiTransport, runtime?.session?.lease],
  );
  return (
    <BrowserRouter>
      <AppRoutes
        key={runtime?.session?.userId || 'public'}
        patientApi={patientApi}
        appointmentApi={appointmentApi}
        catalogApi={catalogApi}
        clinicalApi={clinicalApi}
        diagnosticApi={diagnosticApi}
        pharmacyApi={pharmacyApi}
        billingApi={billingApi}
        transport={apiTransport}
        session={runtime?.session}
      />
    </BrowserRouter>
  );
}
