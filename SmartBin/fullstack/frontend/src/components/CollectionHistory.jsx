import {
  useEffect,
  useState,
} from 'react';

import {
  getCollectionHistory,
} from '../services/collectionService.js';

import {
  isCollectionActor,
} from '../utils/collectionLifecycle.js';

import './CollectionHistory.css';


const ALLOWED_ROLES = new Set([
  'admin',
  'pengelola',
  'petugas',
]);

const PAGE_SIZE = 20;
const MAX_OFFSET = 1000000;


function formatCollectionDate(value) {
  if (
    typeof value !== 'string' ||
    !/^\d{4}-\d{2}-\d{2}$/.test(value)
  ) {
    return 'Tanggal belum tersedia';
  }

  const date = new Date(`${value}T00:00:00+07:00`);

  if (!Number.isFinite(date.getTime())) {
    return 'Tanggal belum tersedia';
  }

  return date.toLocaleDateString('id-ID', {
    timeZone: 'Asia/Jakarta',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}


function formatCollectionTime(value) {
  if (!value) return 'Waktu belum tersedia';

  const date = new Date(value);

  if (!Number.isFinite(date.getTime())) {
    return 'Waktu belum tersedia';
  }

  return `${date.toLocaleString('id-ID', {
    timeZone: 'Asia/Jakarta',
    dateStyle: 'medium',
    timeStyle: 'short',
  })} WIB`;
}


function displayValue(value, fallback = 'Belum tersedia') {
  return typeof value === 'string' && value.trim()
    ? value
    : fallback;
}


function formatCollectionStatus(value) {
  const status = String(value ?? '').trim().toLowerCase();

  if (status === 'selesai') {
    return 'Selesai';
  }

  if (
    status === 'terkonfirmasi' ||
    status === 'confirmed'
  ) {
    return 'Terkonfirmasi';
  }

  return displayValue(
    typeof value === 'string'
      ? value.replaceAll('_', ' ')
      : '',
    'Status belum tersedia'
  );
}


function isValidHistoryItem(item, role, userId) {
  if (
    !item ||
    typeof item !== 'object' ||
    !Number.isSafeInteger(item.id_konfirmasi) ||
    item.id_konfirmasi < 1 ||
    !Number.isSafeInteger(item.id_tong) ||
    item.id_tong < 1 ||
    !isCollectionActor(item.id_petugas)
  ) {
    return false;
  }

  if (
    role === 'petugas' &&
    item.id_petugas.toLowerCase() !== userId.toLowerCase()
  ) {
    return false;
  }

  return true;
}


function CollectionHistoryContent({
  role,
  userId,
}) {
  const [offset, setOffset] = useState(0);
  const [refreshVersion, setRefreshVersion] = useState(0);

  const [state, setState] = useState({
    key: '',
    loading: true,
    error: '',
    results: [],
    hasMore: false,
  });

  const requestKey = `${offset}:${refreshVersion}`;
  const showActor = role !== 'petugas';

  const scope = role === 'petugas'
    ? 'Riwayat saya'
    : 'Seluruh pengangkutan';

  const current = state.key === requestKey;

  const loading = !current || state.loading;
  const error = current ? state.error : '';
  const results = current ? state.results : [];
  const hasMore = current && state.hasMore;


  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setState({
      key: requestKey,
      loading: true,
      error: '',
      results: [],
      hasMore: false,
    });

    async function loadHistory() {
      try {
        const response = await getCollectionHistory(
          PAGE_SIZE,
          offset,
          controller.signal,
          userId
        );

        if (!active || controller.signal.aborted) {
          return;
        }

        const validResponse = (
          response.role === role &&
          response.limit === PAGE_SIZE &&
          response.offset === offset &&
          typeof response.has_more === 'boolean' &&
          Array.isArray(response.results) &&
          response.results.length <= PAGE_SIZE &&
          (!response.has_more ||
            response.results.length === PAGE_SIZE) &&
          response.results.every(item =>
            isValidHistoryItem(
              item,
              role,
              userId
            )
          ) &&
          new Set(
            response.results.map(
              item => item.id_konfirmasi
            )
          ).size === response.results.length
        );

        if (!validResponse) {
          throw new Error(
            'Data riwayat belum dapat diverifikasi.'
          );
        }

        setState({
          key: requestKey,
          loading: false,
          error: '',
          results: response.results,
          hasMore: response.has_more,
        });

      } catch (requestError) {
        if (
          !active ||
          controller.signal.aborted ||
          requestError?.name === 'AbortError'
        ) {
          return;
        }

        setState({
          key: requestKey,
          loading: false,
          error:
            requestError?.message ||
            'Riwayat belum dapat ditampilkan.',
          results: [],
          hasMore: false,
        });
      }
    }

    loadHistory();

    return () => {
      active = false;
      controller.abort();
    };

  }, [
    role,
    userId,
    offset,
    refreshVersion,
    requestKey,
  ]);


  function refreshHistory() {
    setOffset(0);
    setRefreshVersion(value => value + 1);
  }


  function previousPage() {
    if (loading || offset === 0) return;

    setOffset(value =>
      Math.max(0, value - PAGE_SIZE)
    );
  }


  function nextPage() {
    if (
      loading ||
      error ||
      !hasMore ||
      offset + PAGE_SIZE > MAX_OFFSET
    ) {
      return;
    }

    setOffset(offset + PAGE_SIZE);
  }


  return (
    <section
      className="sb-history"
      aria-label="Riwayat pengangkutan"
    >

      <header className="sb-history-hero">
        <span className="sb-history-eyebrow">
          SMARTBIN · PENGANGKUTAN
        </span>

        <h1>Riwayat Pengangkutan</h1>

        <p>
          Pantau aktivitas pengangkutan sampah
          yang telah dikonfirmasi.
        </p>
      </header>


      <div className="sb-history-summary">

        <div className="sb-history-summary-card">
          <span>Aktivitas pada halaman ini</span>

          <strong>
            {loading || error ? '—' : results.length}
          </strong>

          <small>Data riwayat pengangkutan</small>
        </div>

        <div className="sb-history-summary-card">
          <span>Cakupan riwayat</span>

          <strong className="sb-history-scope">
            {scope}
          </strong>

          <small>
            {showActor
              ? 'Aktivitas seluruh Petugas'
              : 'Aktivitas pengangkutan Anda'}
          </small>
        </div>

      </div>


      <div
        className="sb-history-panel"
        aria-busy={loading}
      >

        <div className="sb-history-heading">
          <div>
            <h2>Daftar Pengangkutan</h2>

            <p>
              Aktivitas pengangkutan terbaru
              berdasarkan waktu konfirmasi.
            </p>
          </div>

          <button
            type="button"
            className="sb-history-button"
            disabled={loading}
            onClick={refreshHistory}
          >
            Perbarui Riwayat
          </button>
        </div>


        {loading && (
          <div
            className="sb-history-state"
            role="status"
          >
            Memuat riwayat pengangkutan...
          </div>
        )}


        {!loading && error && (
          <div
            className="sb-history-state sb-history-error"
            role="alert"
          >
            <strong>
              Riwayat belum dapat ditampilkan
            </strong>

            <p>{error}</p>

            <button
              type="button"
              className="sb-history-button"
              onClick={refreshHistory}
            >
              Coba Lagi
            </button>
          </div>
        )}


        {!loading && !error && results.length === 0 && (
          <div
            className="sb-history-state"
            role="status"
          >
            <strong>
              {offset === 0
                ? 'Belum ada riwayat pengangkutan'
                : 'Tidak ada aktivitas pada halaman ini'}
            </strong>

            <p>
              {offset === 0
                ? 'Aktivitas pengangkutan yang berhasil dikonfirmasi akan ditampilkan di sini.'
                : 'Kembali ke halaman sebelumnya atau perbarui riwayat.'}
            </p>
          </div>
        )}


        {!loading && !error && results.length > 0 && (
          <div className="sb-history-records">

            {results.map(item => (
              <article
                className="sb-history-record"
                key={item.id_konfirmasi}
              >

                <div className="sb-history-record-heading">
                  <div>
                    <small>Kode tong</small>

                    <h3>
                      {displayValue(item.kode_tong)}
                    </h3>
                  </div>

                  <span className="sb-history-status">
                    {formatCollectionStatus(
                      item.status_konfirmasi
                    )}
                  </span>
                </div>


                <dl className="sb-history-details">

                  <div>
                    <dt>Tanggal pengangkutan</dt>
                    <dd>
                      {formatCollectionDate(
                        item.tanggal_pengangkutan
                      )}
                    </dd>
                  </div>

                  <div>
                    <dt>Waktu konfirmasi</dt>
                    <dd>
                      {formatCollectionTime(
                        item.waktu_konfirmasi
                      )}
                    </dd>
                  </div>

                  {showActor && (
                    <div className="sb-history-actor">
                      <dt>ID Petugas</dt>
                      <dd>
                        {item.id_petugas}
                      </dd>
                    </div>
                  )}

                </dl>


                <div className="sb-history-note">
                  <span>Catatan pengangkutan</span>

                  <p>
                    {displayValue(
                      item.catatan,
                      'Tidak ada catatan.'
                    )}
                  </p>
                </div>

              </article>
            ))}

          </div>
        )}


        {!loading && !error && (
          <nav
            className="sb-history-pagination"
            aria-label="Navigasi halaman riwayat"
          >

            <span>
              {results.length > 0
                ? `${offset + 1}–${offset + results.length} aktivitas`
                : '0 aktivitas pada halaman ini'}
            </span>

            <div className="sb-history-pagination-actions">

              <button
                type="button"
                className="sb-history-button"
                disabled={offset === 0}
                onClick={previousPage}
              >
                Sebelumnya
              </button>

              <button
                type="button"
                className="sb-history-button"
                disabled={
                  !hasMore ||
                  offset + PAGE_SIZE > MAX_OFFSET
                }
                onClick={nextPage}
              >
                Berikutnya
              </button>

            </div>

          </nav>
        )}

      </div>

    </section>
  );
}


export default function CollectionHistory({
  role,
  userId,
}) {
  if (
    !ALLOWED_ROLES.has(role) ||
    !isCollectionActor(userId)
  ) {
    return (
      <section className="sb-history">
        <div
          className="sb-history-state"
          role="alert"
        >
          Riwayat pengangkutan tidak tersedia
          untuk akun ini.
        </div>
      </section>
    );
  }

  return (
    <CollectionHistoryContent
      key={`${role}:${userId.toLowerCase()}`}
      role={role}
      userId={userId}
    />
  );
}
