import { createServer, request as httpRequest } from 'node:http';
import { request as httpsRequest } from 'node:https';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { resolve, join } from 'node:path';
import { loadCatalog, publicCatalog } from './catalog.mjs';

const require = createRequire(import.meta.url);
const swaggerDirectory = require('swagger-ui-dist').getAbsoluteFSPath();
const publicDirectory = fileURLToPath(new URL('./public/', import.meta.url));
const hopHeaders = new Set([
  'connection',
  'keep-alive',
  'proxy-authenticate',
  'proxy-authorization',
  'te',
  'trailer',
  'transfer-encoding',
  'upgrade',
]);

export function gatewayTarget(value = 'http://127.0.0.1:8080') {
  const url = new URL(value);
  if (
    !['http:', 'https:'].includes(url.protocol) ||
    !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname) ||
    url.username ||
    url.password ||
    url.pathname !== '/' ||
    url.search ||
    url.hash
  ) {
    throw Error('Gateway phải là URL gốc localhost, không chứa tài khoản hoặc đường dẫn.');
  }
  return url;
}

export function createPortal({ gateway = 'http://127.0.0.1:8080', catalog = loadCatalog() } = {}) {
  const target = gatewayTarget(gateway);
  const files = new Map([
    ['/', [join(publicDirectory, 'index.html'), 'text/html; charset=utf-8']],
    ['/index.html', [join(publicDirectory, 'index.html'), 'text/html; charset=utf-8']],
    ['/portal.js', [join(publicDirectory, 'portal.js'), 'text/javascript; charset=utf-8']],
    ['/portal.css', [join(publicDirectory, 'portal.css'), 'text/css; charset=utf-8']],
    ['/swagger-ui.css', [join(swaggerDirectory, 'swagger-ui.css'), 'text/css; charset=utf-8']],
    [
      '/swagger-ui-bundle.js',
      [join(swaggerDirectory, 'swagger-ui-bundle.js'), 'text/javascript; charset=utf-8'],
    ],
  ]);
  function json(res, status, value) {
    res.writeHead(status, {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
    });
    res.end(JSON.stringify(value));
  }
  return createServer((req, res) => {
    if (!req.url?.startsWith('/') || req.url.startsWith('//')) {
      json(res, 400, { error: 'Đường dẫn không hợp lệ.' });
      return;
    }
    const url = new URL(req.url, 'http://localhost');
    if (
      url.pathname === '/api/v1/internal' ||
      url.pathname.startsWith('/api/v1/internal/') ||
      (req.method === 'POST' &&
        ['/api/v1/charges', '/api/v1/diagnostic-orders'].includes(url.pathname.replace(/\/$/, '')))
    ) {
      json(res, 404, { error: 'Tuyến nội bộ chỉ dùng để xem hợp đồng, không được proxy.' });
      return;
    }
    if (url.pathname.startsWith('/api/v1/')) {
      if (!['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'].includes(req.method)) {
        json(res, 405, { error: 'Phương thức không hỗ trợ.' });
        return;
      }
      const headers = Object.fromEntries(
        Object.entries(req.headers).filter(([key]) => !hopHeaders.has(key)),
      );
      headers.host = target.host;
      const upstream = (target.protocol === 'https:' ? httpsRequest : httpRequest)(
        new URL(url.pathname + url.search, target),
        { method: req.method, headers },
        (response) => {
          const safeHeaders = Object.fromEntries(
            Object.entries(response.headers).filter(([key]) => !hopHeaders.has(key)),
          );
          res.writeHead(response.statusCode ?? 502, safeHeaders);
          response.on('error', () => res.destroy());
          response.pipe(res);
        },
      );
      upstream.setTimeout(60000, () => upstream.destroy(Error('Gateway timeout')));
      upstream.on('error', () => {
        if (!res.headersSent)
          json(res, 502, {
            error: {
              code: 'GATEWAY_UNAVAILABLE',
              message: 'Chưa kết nối được Gateway. Hãy bật backend localhost rồi thử lại.',
            },
          });
        else res.destroy();
      });
      res.on('close', () => {
        if (!res.writableEnded) upstream.destroy();
      });
      req.on('aborted', () => upstream.destroy());
      req.pipe(upstream);
      return;
    }
    if (!['GET', 'HEAD'].includes(req.method)) {
      json(res, 405, { error: 'Chỉ hỗ trợ đọc tài liệu tại đường dẫn này.' });
      return;
    }
    if (url.pathname === '/catalog.json') {
      json(res, 200, { entries: publicCatalog(catalog), gateway: target.origin });
      return;
    }
    const match = /^\/specs\/([a-z-]+)\.json$/.exec(url.pathname);
    if (match) {
      const item = catalog.find((candidate) => candidate.id === match[1]);
      json(res, item ? 200 : 404, item?.spec ?? { error: 'Không có hợp đồng này.' });
      return;
    }
    const file = files.get(url.pathname);
    if (!file) {
      json(res, 404, {
        error: 'Không có trang này. API nội bộ không được proxy qua cổng Swagger.',
      });
      return;
    }
    const content = readFileSync(file[0]);
    res.writeHead(200, {
      'Content-Type': file[1],
      'Content-Length': content.length,
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
    });
    res.end(req.method === 'HEAD' ? undefined : content);
  });
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const port = Number(process.env.HQH_SWAGGER_PORT ?? 18080);
  if (!Number.isInteger(port) || port < 1024 || port > 65535)
    throw Error('Cổng Swagger không hợp lệ.');
  const server = createPortal({ gateway: process.env.HQH_SWAGGER_GATEWAY_URL });
  server.on('error', (error) => {
    console.error('Không mở được Swagger:', error.code ?? error.message);
    process.exitCode = 1;
  });
  server.listen(port, '127.0.0.1', () => console.log(`HQH Care Swagger: http://127.0.0.1:${port}`));
  for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => server.close());
}
