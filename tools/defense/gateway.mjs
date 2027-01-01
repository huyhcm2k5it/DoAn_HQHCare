import { readFileSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
import { createPatientApi } from '../../apps/web/src/features/patient/api.ts';
import { createAppointmentApi } from '../../apps/web/src/features/appointment/api.ts';
import { createBillingApi } from '../../apps/web/src/features/billing/api.ts';
import { createCatalogApi } from '../../apps/web/src/features/catalog/api.ts';
import { createClinicalApi } from '../../apps/web/src/features/clinical/api.ts';
import { createDiagnosticApi } from '../../apps/web/src/features/diagnostic/api.ts';
import { createPharmacyApi } from '../../apps/web/src/features/pharmacy/api.ts';

export const accounts = {
  patient: '0321959836',
  doctor: '0966372401',
  staff: '0909999904',
  reviewer: '0839271370',
};
export async function connect(port, profileKey) {
  if (!['8080', '5173', '15173'].includes(port)) throw Error('Cổng gateway không hợp lệ');
  const base = 'http://127.0.0.1:' + port;
  const users = JSON.parse(
    readFileSync(
      new URL('../../services/identity/.env.demo-passwords.json', import.meta.url),
      'utf8',
    ).replace(/^\uFEFF/, ''),
  );
  async function login(role, phone) {
    const user = users.find((x) => x.phone === phone && x.status === 'ACTIVE');
    if (!user?.new_password) throw Error('Thiếu tài khoản demo ' + role);
    let token, refreshToken, refreshAfter, refreshing;
    function remember(auth) {
      token = auth.accessToken;
      refreshToken = auth.refreshToken;
      refreshAfter = Date.now() + (auth.expiresInSeconds - 60) * 1000;
    }
    async function send(path, init = {}) {
      if (!path.startsWith('/api/v1/')) throw Error('Đường dẫn API không hợp lệ');
      if (refreshToken && Date.now() >= refreshAfter && path !== '/api/v1/auth/refresh') {
        refreshing ??= data('auth/refresh', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refreshToken }),
        })
          .then(remember)
          .finally(() => {
            refreshing = undefined;
          });
        await refreshing;
      }
      const headers = new Headers(init.headers);
      if (token) headers.set('Authorization', 'Bearer ' + token);
      if (path === '/api/v1/patients' && init.method === 'POST')
        headers.set('Idempotency-Key', profileKey());
      for (let attempt = 0; ; attempt++) {
        const res = await fetch(base + path, {
          ...init,
          headers,
          redirect: 'error',
          signal: AbortSignal.timeout(35000),
        });
        if (
          attempt >= 2 ||
          (init.method ?? 'GET') !== 'GET' ||
          ![502, 503, 504].includes(res.status)
        )
          return res;
        await res.body?.cancel();
        await new Promise((resolve) => setTimeout(resolve, 1500 * (attempt + 1)));
      }
    }
    async function data(path, init) {
      const r = await send('/api/v1/' + path, init);
      const body = await r.json().catch(() => null);
      if (!r.ok || !body?.data) throw Error([role, path, r.status, body?.error?.code].join(' '));
      return body.data;
    }
    remember(
      await data('auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Idempotency-Key': randomUUID() },
        body: JSON.stringify({
          phone,
          password: user.new_password,
          loginView: role === 'patient' ? 'patient' : 'staff',
        }),
      }),
    );
    const session = await data('auth/session');
    if (!token || session.userId !== user.user_id || session.actorType !== user.role)
      throw Error('Sai tài khoản demo ' + role);
    async function lease(action) {
      const value = (await data('auth/session?action=' + encodeURIComponent(action)))
        .authorizationLease;
      if (!value) throw Error('Thiếu quyền ' + role + ' ' + action);
      return value;
    }
    const opts = { authorizationLease: lease };
    const caps = new Set(session.capabilities.filter((x) => x.enabled).map((x) => x.capability));
    return {
      data,
      caps,
      patient: createPatientApi(send, opts),
      appointment: createAppointmentApi(send, lease),
      billing: createBillingApi(send, lease),
      clinical: createClinicalApi(send, opts),
      catalog: createCatalogApi(send, opts),
      pharmacy: createPharmacyApi(send, opts),
      diagnostic: createDiagnosticApi(send, opts),
    };
  }
  const result = {};
  for (const [role, phone] of Object.entries(accounts)) result[role] = await login(role, phone);
  return result;
}
