import { useEffect, useState } from 'react';
import SmartBinSelect from './SmartBinSelect';

import {
  getDailyAnalysisHistory,
} from '../services/clusteringDailyAdminService';


const PAGE_SIZE = 10;

const sourceNames = {
  gabungan: 'Semua Tong Sampah',
  fisik: 'Tong Sampah Fisik',
  simulasi: 'Tong Sampah Virtual',
};


function formatDate(value) {

  const date = new Date(`${value}T00:00:00Z`);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat('id-ID', {
    timeZone: 'UTC',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(date);

}


export default function DailyAnalysisHistory({
  onSelect,
  busy = false,
  refreshKey = 0,
}) {

  const [tanggal, setTanggal] = useState('');
  const [sumber, setSumber] = useState('');
  const [status, setStatus] = useState('');
  const [offset, setOffset] = useState(0);

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);

  const requestKey = JSON.stringify([
    tanggal,
    sumber,
    status,
    offset,
    retry,
    refreshKey,
  ]);

  const [previousRequestKey, setPreviousRequestKey] =
    useState(requestKey);

  // Reset the displayed result when request parameters change.
  if (previousRequestKey !== requestKey) {
    setPreviousRequestKey(requestKey);
    setLoading(true);
    setError('');
    setData(null);
  }


  useEffect(() => {

    const controller = new AbortController();

    let active = true;

    getDailyAnalysisHistory(
      {
        tanggal,
        sumber,
        status,
        limit: PAGE_SIZE,
        offset,
      },
      { signal: controller.signal },
    )
      .then((result) => {

        if (active) setData(result);

      })
      .catch((err) => {

        if (
          active &&
          err.name !== 'AbortError'
        ) {

          setError(
            err.message ||
            'Riwayat analisis belum dapat ditampilkan.'
          );

        }

      })
      .finally(() => {

        if (active) setLoading(false);

      });

    return () => {

      active = false;
      controller.abort();

    };

  }, [
    tanggal,
    sumber,
    status,
    offset,
    retry,
    refreshKey,
  ]);


  function updateFilter(setter, value) {

    setOffset(0);
    setter(value);

  }


  function resetFilters() {

    setTanggal('');
    setSumber('');
    setStatus('');
    setOffset(0);

  }


  return (

    <section
      className="daily-history"
      aria-label="Riwayat analisis AI"
    >

      <div className="daily-history-heading">

        <div>

          <h3>Riwayat Analisis</h3>

          <p>
            Pilih hasil yang telah disimpan untuk
            melihat detail atau melanjutkan publikasi analisis gabungan.
          </p>

        </div>

        <button
          type="button"
          className="daily-admin-btn secondary"
          disabled={loading || busy}
          onClick={() => setRetry((value) => value + 1)}
        >
          Perbarui Daftar
        </button>

      </div>

      <div className="daily-history-filters">

        <label>

          <span>Tanggal analisis</span>

          <input
            type="date"
            value={tanggal}
            disabled={busy}
            onChange={(event) =>
              updateFilter(
                setTanggal,
                event.target.value
              )
            }
          />

        </label>

        <label htmlFor="daily-history-source">

          <span>Jenis tong sampah</span>

          <SmartBinSelect
            id="daily-history-source"
            value={sumber}
            disabled={busy}
            placeholder="Semua jenis"
            options={[
              { value: '', label: 'Semua jenis' },
              ...Object.entries(sourceNames).map(
                ([value, label]) => ({ value, label })
              ),
            ]}
            onChange={(value) =>
              updateFilter(setSumber, value)
            }
          />

        </label>

        <label htmlFor="daily-history-status">

          <span>Status publikasi</span>

          <SmartBinSelect
            id="daily-history-status"
            value={status}
            disabled={busy}
            placeholder="Semua status"
            options={[
              { value: '', label: 'Semua status' },
              {
                value: 'draft',
                label: 'Belum dipublikasikan',
              },
              {
                value: 'publikasi_pengujian',
                label: 'Sudah dipublikasikan',
              },
            ]}
            onChange={(value) =>
              updateFilter(setStatus, value)
            }
          />

        </label>

        <button
          type="button"
          className="daily-admin-btn secondary"
          disabled={busy}
          onClick={resetFilters}
        >
          Reset Filter
        </button>

      </div>

      {loading && (

        <div
          className="daily-admin-note"
          role="status"
        >
          Memuat riwayat analisis...
        </div>

      )}

      {error && (

        <div
          className="daily-admin-message error"
          role="alert"
        >
          {error}
        </div>

      )}

      {!loading && !error && data && (

        <>

          {data.hasil.length === 0 && (

            <div className="daily-history-empty">

              <strong>
                Belum ada hasil analisis
              </strong>

              <p>
                Tidak ada hasil yang sesuai dengan
                filter pilihan Anda.
              </p>

            </div>

          )}

          <div className="daily-history-list">

            {data.hasil.map((item) => (

              <article
                className="daily-history-card"
                key={item.id_run}
              >

                <div className="daily-history-card-top">

                  <div>

                    <h3>
                      {formatDate(item.tanggal)}
                    </h3>

                    <p>
                      {sourceNames[item.sumber]}
                    </p>

                  </div>

                  <span className={
                    `daily-admin-status ${
                      item.status_publikasi ===
                        'publikasi_pengujian'
                        ? 'published'
                        : 'draft'
                    }`
                  }>

                    {item.status_publikasi ===
                      'publikasi_pengujian'
                      ? (
                          item.sumber === 'gabungan'
                            ? 'Dipublikasikan'
                            : 'Publikasi terdahulu'
                        )
                      : 'Belum dipublikasikan'}

                  </span>

                </div>

                <div className="daily-history-stats">

                  <div>
                    <strong>{item.jumlah_tong}</strong>
                    <span>Total tong</span>
                  </div>

                  <div>
                    <strong>
                      {item.jumlah_terkelompok}
                    </strong>
                    <span>Terkelompok</span>
                  </div>

                  <div>
                    <strong>
                      {item.jumlah_belum_terkelompok}
                    </strong>
                    <span>Belum terkelompok</span>
                  </div>

                </div>

                <button
                  type="button"
                  className="daily-admin-btn secondary"
                  disabled={busy}
                  onClick={() => onSelect(item.id_run)}
                >
                  Lihat Detail Analisis
                </button>

              </article>

            ))}

          </div>

          <div className="daily-history-pagination">

            <span>

              {data.hasil.length > 0
                ? `${offset + 1}–${
                    offset + data.hasil.length
                  } dari ${data.total} hasil`
                : `${data.total} hasil tersedia`}

            </span>

            {(offset > 0 || data.has_more) && (

            <div>

              <button
                type="button"
                className="daily-admin-btn secondary"
                disabled={offset === 0 || busy}
                onClick={() =>
                  setOffset((value) =>
                    Math.max(0, value - PAGE_SIZE)
                  )
                }
              >
                Sebelumnya
              </button>

              <button
                type="button"
                className="daily-admin-btn secondary"
                disabled={!data.has_more || busy}
                onClick={() =>
                  setOffset((value) =>
                    value + PAGE_SIZE
                  )
                }
              >
                Berikutnya
              </button>

            </div>

            )}

          </div>

        </>

      )}

    </section>

  );

}
