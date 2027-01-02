async function start() {
  const response = await fetch('/catalog.json', { cache: 'no-store' });
  if (!response.ok) throw Error('Không tải được danh sách hợp đồng.');
  const { entries, gateway } = await response.json();
  const requested = new URL(location.href).searchParams.get('service');
  const selected = entries.find((entry) => entry.id === requested) ?? entries[0];
  const select = document.querySelector('#service');
  select.replaceChildren(
    ...entries.map((entry) => {
      const option = document.createElement('option');
      option.value = entry.id;
      option.textContent = entry.label;
      option.selected = entry.id === selected.id;
      return option;
    }),
  );
  select.disabled = false;
  select.addEventListener('change', () => {
    const url = new URL(location.href);
    url.searchParams.set('service', select.value);
    url.hash = '';
    location.assign(url.href);
  });
  document.querySelector('#service-info').textContent =
    `${selected.count} thao tác · Phụ trách: ${selected.owner} · Nguồn: ${selected.source}`;
  document.querySelector('#readonly-note').hidden = !selected.readonly;
  document.querySelector('#raw-spec').href = `/specs/${selected.id}.json`;
  document.querySelector('#totals').textContent =
    `${entries.filter((entry) => !entry.readonly).length} service · ${entries.filter((entry) => !entry.readonly).reduce((n, entry) => n + entry.count, 0)} thao tác qua Gateway · ${entries.filter((entry) => entry.readonly).reduce((n, entry) => n + entry.count, 0)} thao tác nội bộ chỉ đọc · ${gateway}`;
  const uuid = document.querySelector('#uuid');
  uuid.value = crypto.randomUUID();
  document.querySelector('#new-uuid').addEventListener('click', () => {
    uuid.value = crypto.randomUUID();
    document.querySelector('#copy-status').textContent = '';
  });
  document.querySelector('#copy-uuid').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(uuid.value);
      document.querySelector('#copy-status').textContent = 'Đã sao chép.';
    } catch {
      uuid.select();
      document.querySelector('#copy-status').textContent = 'Nhấn Ctrl+C để sao chép.';
    }
  });
  SwaggerUIBundle({
    url: `/specs/${selected.id}.json`,
    dom_id: '#swagger-ui',
    presets: [SwaggerUIBundle.presets.apis],
    deepLinking: true,
    displayOperationId: true,
    filter: true,
    docExpansion: 'list',
    defaultModelsExpandDepth: 0,
    persistAuthorization: false,
    validatorUrl: null,
    supportedSubmitMethods: selected.readonly
      ? []
      : ['get', 'post', 'put', 'patch', 'delete', 'options', 'head'],
    requestInterceptor: (request) => {
      const url = new URL(request.url, location.href);
      // Swagger also uses this interceptor to load its specification.
      if (
        url.origin !== location.origin ||
        !(
          url.pathname.startsWith('/specs/') ||
          (!selected.readonly && url.pathname.startsWith('/api/v1/'))
        )
      ) {
        throw Error(
          'Chỉ gọi API công khai qua Gateway localhost. Tuyến nội bộ chỉ dùng để xem hợp đồng.',
        );
      }
      return request;
    },
  });
}

start().catch((error) => {
  const notice = document.querySelector('#load-error');
  notice.hidden = false;
  notice.textContent = 'Không mở được Swagger: ' + error.message;
});
