import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { createPortal, gatewayTarget } from './server.mjs';
import { loadCatalog, operationCount, readContract } from './catalog.mjs';

const methods = new Set(['get', 'post', 'put', 'patch', 'delete', 'options', 'head', 'trace']);
async function listen(server) {
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  return `http://127.0.0.1:${server.address().port}`;
}
async function close(server) {
  server.closeAllConnections();
  await new Promise((resolve, reject) =>
    server.close((error) => (error ? reject(error) : resolve())),
  );
}

test('all 96 contracted operations appear exactly once across public/internal views', () => {
  const catalog = loadCatalog();
  assert.equal(catalog.length, 15);
  assert.equal(catalog.filter((item) => !item.readonly).length, 10);
  assert.equal(
    catalog.filter((item) => !item.readonly).reduce((n, item) => n + item.count, 0),
    90,
  );
  assert.equal(
    catalog.filter((item) => item.readonly).reduce((n, item) => n + item.count, 0),
    6,
  );
  const bySource = new Map();
  for (const entry of catalog) {
    const operations = bySource.get(entry.source) ?? [];
    for (const [path, item] of Object.entries(entry.spec.paths))
      for (const method of Object.keys(item))
        if (methods.has(method)) operations.push(method + ' ' + path);
    bySource.set(entry.source, operations);
    if (!entry.readonly) {
      for (const path of Object.keys(entry.spec.paths)) {
        const base = entry.spec.servers[0].url;
        assert.ok((base === '/' ? path : base + path).startsWith('/api/v1/'));
        assert.equal(path.startsWith('/api/v1/internal/'), false);
      }
    }
  }
  for (const [source, actual] of bySource) {
    const contract = readContract(source.replace(/^contracts\//, ''));
    assert.equal(actual.length, operationCount(contract));
    assert.equal(new Set(actual).size, actual.length);
  }
});

test('every internal JSON reference still resolves after splitting AI views', () => {
  for (const entry of loadCatalog()) {
    function visit(value) {
      if (Array.isArray(value)) {
        value.forEach(visit);
        return;
      }
      if (!value || typeof value !== 'object') return;
      if (value.$ref) {
        assert.ok(value.$ref.startsWith('#/'));
        let target = entry.spec;
        for (const token of value.$ref.slice(2).split('/')) {
          target = target?.[decodeURIComponent(token.replaceAll('~1', '/').replaceAll('~0', '~'))];
          assert.notEqual(target, undefined, entry.id + ' ' + value.$ref);
        }
      }
      Object.values(value).forEach(visit);
    }
    visit(entry.spec);
  }
});

test('Vietnamese display metadata preserves all wire-level operation and schema rules', () => {
  function wire(value) {
    if (Array.isArray(value)) return value.map(wire);
    if (!value || typeof value !== 'object') return value;
    return Object.fromEntries(
      Object.entries(value)
        .filter(
          ([key]) =>
            !['description', 'summary', 'title', 'servers', 'x-source-contract'].includes(key),
        )
        .map(([key, child]) => [
          key,
          ['example', 'examples', 'default', 'enum', 'const'].includes(key) ? child : wire(child),
        ]),
    );
  }
  function vietnamese(value) {
    if (!value || typeof value !== 'object') return;
    for (const [key, child] of Object.entries(value)) {
      if (['example', 'examples', 'default', 'enum', 'const'].includes(key) || key.startsWith('x-'))
        continue;
      if (['summary', 'description', 'title'].includes(key) && typeof child === 'string' && child)
        assert.match(child, /[À-ỹ]/u, child);
      else vietnamese(child);
    }
  }
  for (const entry of loadCatalog()) {
    const original = readContract(entry.source.replace(/^contracts\//, ''));
    vietnamese(entry.spec);
    assert.deepEqual(wire(entry.spec.components), wire(original.components));
    for (const [path, item] of Object.entries(entry.spec.paths)) {
      for (const [method, operation] of Object.entries(item)) {
        if (!methods.has(method)) continue;
        assert.ok(operation.summary && operation.description, operation.operationId);
        assert.deepEqual(
          wire(operation),
          wire(original.paths[path][method]),
          operation.operationId,
        );
      }
    }
  }
  assert.equal(
    loadCatalog().find((entry) => entry.id === 'identity').spec.paths['/api/v1/auth/register'].post
      .summary,
    'Tạo tài khoản bệnh nhân',
  );
});

test('recovery POST operations are read-only while GET on the same paths still proxies', async () => {
  const seen = [];
  const gateway = createServer((req, res) => {
    seen.push(req.method + ' ' + req.url);
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end('{"data":[]}');
  });
  const target = await listen(gateway);
  const catalog = loadCatalog();
  const portal = createPortal({ gateway: target, catalog });
  const base = await listen(portal);
  try {
    for (const [service, path, id] of [
      ['billing', '/api/v1/charges', 'BI_001'],
      ['diagnostic', '/api/v1/diagnostic-orders', 'DI_001'],
    ]) {
      assert.ok(catalog.find((entry) => entry.id === service).spec.paths[path].get);
      assert.equal(catalog.find((entry) => entry.id === service).spec.paths[path].post, undefined);
      assert.equal(
        catalog.find((entry) => entry.id === service + '-internal').spec.paths[path].post
          .operationId,
        id,
      );
      assert.equal((await fetch(base + path, { method: 'POST' })).status, 404);
      assert.equal((await fetch(base + path + '/', { method: 'POST' })).status, 404);
      assert.equal((await fetch(base + path)).status, 200);
    }
    assert.deepEqual(seen, ['GET /api/v1/charges', 'GET /api/v1/diagnostic-orders']);
  } finally {
    await close(portal);
    await close(gateway);
  }
});

test('gateway configuration is confined to a loopback origin', () => {
  assert.equal(gatewayTarget().origin, 'http://127.0.0.1:8080');
  for (const url of [
    'https://example.com',
    'file:///etc/passwd',
    'http://u:p@127.0.0.1',
    'http://127.0.0.1/private',
    'http://127.0.0.1/?token=x',
  ])
    assert.throws(() => gatewayTarget(url));
});

test('portal serves local Swagger assets and strips private file paths from its catalog', async () => {
  const portal = createPortal();
  const base = await listen(portal);
  try {
    for (const path of [
      '/',
      '/portal.js',
      '/portal.css',
      '/swagger-ui.css',
      '/swagger-ui-bundle.js',
      '/specs/catalog.json',
    ]) {
      const response = await fetch(base + path);
      assert.equal(response.status, 200, path);
      await response.arrayBuffer();
    }
    const response = await fetch(base + '/catalog.json');
    const data = await response.json();
    assert.equal(data.entries.length, 15);
    assert.equal(JSON.stringify(data).includes('sourcePath'), false);
    for (const path of [
      '/internal/patients/one/care-access',
      '/api/v1/internal/users/resolve?phone=fixture',
      '/api/v1/internal',
      '/admin/models',
      '/ai/health',
      '/.env',
      '/specs/unknown.json',
    ]) {
      const response = await fetch(base + path);
      assert.equal(response.status, 404, path);
    }
  } finally {
    await close(portal);
  }
});

test('API proxy preserves actor token, lease, idempotency, method, query and exact body', async () => {
  let observed;
  const gateway = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    observed = {
      method: req.method,
      url: req.url,
      headers: req.headers,
      body: Buffer.concat(chunks).toString(),
    };
    res.writeHead(409, {
      'Content-Type': 'application/json',
      'X-Correlation-ID': 'test-correlation',
    });
    res.end(JSON.stringify({ error: { code: 'STATE_CONFLICT' } }));
  });
  const target = await listen(gateway);
  const portal = createPortal({ gateway: target });
  const base = await listen(portal);
  try {
    const body = JSON.stringify({ expectedVersion: 5 });
    const response = await fetch(base + '/api/v1/visits/example/complete?test=yes', {
      method: 'POST',
      headers: {
        Authorization: 'Bearer fixture-token',
        'X-Authorization-Lease': 'fixture-lease',
        'Idempotency-Key': 'fixture-intent',
        'Content-Type': 'application/json',
      },
      body,
    });
    assert.equal(response.status, 409);
    assert.equal(response.headers.get('x-correlation-id'), 'test-correlation');
    assert.deepEqual(await response.json(), { error: { code: 'STATE_CONFLICT' } });
    assert.equal(observed.method, 'POST');
    assert.equal(observed.url, '/api/v1/visits/example/complete?test=yes');
    assert.equal(observed.body, body);
    assert.equal(observed.headers.authorization, 'Bearer fixture-token');
    assert.equal(observed.headers['x-authorization-lease'], 'fixture-lease');
    assert.equal(observed.headers['idempotency-key'], 'fixture-intent');
  } finally {
    await close(portal);
    await close(gateway);
  }
});

test('unavailable gateway returns an explicit failure without fabricating API success', async () => {
  const gateway = createServer();
  const target = await listen(gateway);
  await close(gateway);
  const portal = createPortal({ gateway: target });
  const base = await listen(portal);
  try {
    const response = await fetch(base + '/api/v1/departments');
    assert.equal(response.status, 502);
    assert.equal((await response.json()).error.code, 'GATEWAY_UNAVAILABLE');
  } finally {
    await close(portal);
  }
});
