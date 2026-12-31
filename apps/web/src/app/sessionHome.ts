import type { WebSession } from './runtime';

// The first permitted workspace is also the default landing page.
const staffDestinations = [
  { label: 'Quản trị hệ thống', path: '/staff/summary', roles: ['ADMIN'] },
  { label: 'Quầy tiếp nhận', path: '/staff/reception', roles: ['RECEPTION'] },
  {
    label: 'Phòng xét nghiệm',
    path: '/staff/diagnostic',
    roles: ['LAB_TECH', 'LAB_REVIEW'],
  },
  { label: 'Thu ngân & viện phí', path: '/staff/cashier', roles: ['CASHIER'] },
  { label: 'Quầy dược', path: '/staff/pharmacy', roles: ['PHARMACY'] },
] as const;

export function staffWorkspaces(session?: WebSession) {
  if (session?.actorType !== 'STAFF') return [];
  return staffDestinations.filter(({ roles }) =>
    roles.some((role) => session.capabilities.includes(role)),
  );
}

export function homeForSession(session?: WebSession) {
  if (!session) return '/login';
  if (session.actorType === 'DOCTOR') return '/doctor/clinical';
  if (session.actorType === 'STAFF')
    return staffWorkspaces(session)[0]?.path ?? '/staff/no-access';
  return '/patient/home';
}
