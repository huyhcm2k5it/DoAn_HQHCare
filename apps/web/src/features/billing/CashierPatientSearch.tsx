import { useEffect, useState } from 'react';
import type { PatientApi, PatientProfile } from '../patient/types';
import { CashierError } from './CashierUI';

export function CashierPatientSearch({
  api,
  onSelect,
}: {
  api?: PatientApi;
  onSelect: (patient: Pick<PatientProfile, 'id' | 'fullName'>) => void;
}) {
  const [text, setText] = useState('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [rows, setRows] = useState<Pick<PatientProfile, 'id' | 'fullName'>[]>(
    [],
  );
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>();
  useEffect(() => {
    if (!query) return;
    const controller = new AbortController();
    setRows([]);
    setTotal(0);
    setError(undefined);
    setLoading(true);
    async function load() {
      if (!api?.searchForBilling) throw Error('Chưa kết nối tìm kiếm hồ sơ.');
      const data = await api.searchForBilling(query, page, controller.signal);
      if (controller.signal.aborted) return;
      setRows(data.items);
      setTotal(data.total);
    }
    void load()
      .catch((e) => {
        if (!controller.signal.aborted) setError(e);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [api, query, page, revision]);
  return (
    <section
      className="hc-card hc-patient-search"
      aria-label="Tìm bệnh nhân theo tên"
    >
      <form
        className="hc-search"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(text.trim());
          setPage(1);
          setRevision((v) => v + 1);
        }}
      >
        <input
          aria-label="Tên bệnh nhân"
          placeholder="Nhập tên bệnh nhân…"
          value={text}
          minLength={2}
          maxLength={128}
          required
          onChange={(e) => setText(e.target.value)}
        />
        <button
          className="hc-button"
          disabled={text.trim().length < 2}
          type="submit"
        >
          Tìm bệnh nhân
        </button>
      </form>
      {loading && <p role="status">Đang tìm bệnh nhân…</p>}
      {error !== undefined && <CashierError error={error} />}
      {!loading && !error && query && (
        <>
          <p role="status">
            {total
              ? `Tìm thấy ${total} hồ sơ. Chọn hồ sơ để xem khoản thu.`
              : 'Không tìm thấy bệnh nhân.'}
          </p>
          <ul className="hc-patient-results">
            {rows.map((row) => (
              <li key={row.id}>
                <button
                  type="button"
                  className="hc-button"
                  onClick={() => onSelect(row)}
                >
                  <strong>{row.fullName}</strong>
                  <span>Mã hồ sơ {row.id}</span>
                </button>
              </li>
            ))}
          </ul>
          {total > 10 && (
            <nav className="hc-pagination" aria-label="Trang kết quả bệnh nhân">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                Trước
              </button>
              <span>
                Trang {page} / {Math.ceil(total / 10)}
              </span>
              <button
                disabled={page * 10 >= total}
                onClick={() => setPage((p) => p + 1)}
              >
                Sau
              </button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}
