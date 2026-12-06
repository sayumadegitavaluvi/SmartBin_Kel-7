import { useEffect, useRef, useState } from 'react';

import {
  getInternalReports,
  getInternalReport,
  updateReportStatus,
  reviewReport,
  getInternalReportPhoto,
} from '../services/internalReportService';

import SmartBinSelect from '../components/SmartBinSelect';
import './InternalReportPage.css';

const categories = {
  sampah_penuh: 'Sampah penuh',
  belum_diangkut: 'Belum diangkut',
  berserakan: 'Sampah berserakan',
  sensor_rusak: 'Sensor rusak',
  tong_rusak: 'Tong rusak',
  masalah_aplikasi: 'Masalah aplikasi',
  lainnya: 'Lainnya',
};

const statuses = {
  menunggu: 'Menunggu Penanganan',
  perlu_tinjauan: 'Perlu Tinjauan Admin',
  diproses: 'Sedang Diproses',
  selesai: 'Selesai',
  ditolak: 'Ditolak',
};

const roleLabels = {
  admin: 'Admin',
  petugas: 'Petugas',
  pengelola: 'Pengelola',
};

const routable = [
  'sampah_penuh',
  'belum_diangkut',
  'berserakan',
  'sensor_rusak',
  'tong_rusak',
];

function formatDate(value) {
  return value
    ? new Date(value).toLocaleString('id-ID', {
        timeZone: 'Asia/Jakarta',
      }) + ' WIB'
    : '—';
}

export default function InternalReportPage({
  profile,
  bins = [],
}) {
  const role = profile?.internal_role;

  const [reports, setReports] = useState([]);
  const [selected, setSelected] = useState(null);
  const [filter, setFilter] = useState('semua');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [note, setNote] = useState('');
  const [category, setCategory] = useState('');
  const [photoUrl, setPhotoUrl] = useState('');
  const [photoError, setPhotoError] = useState('');
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);

  const actionLock = useRef(false);
  const rejectDialogRef = useRef(null);

  function openRejectDialog() {
    if (busy || !selected || actionLock.current) return;

    if (note.trim().length < 10) {
      setError('Catatan penolakan minimal 10 karakter.');
      return;
    }

    setError('');
    rejectDialogRef.current?.showModal();
  }

  function closeRejectDialog() {
    rejectDialogRef.current?.close();
  }

  function confirmReject() {
    closeRejectDialog();
    handleAction('ditolak');
  }

  const limit = 50;

  async function loadReports(nextOffset = offset) {
    setLoading(true);
    setError('');

    try {
      const data = await getInternalReports(
        limit,
        nextOffset
      );

      setReports(data.results || []);
      setHasMore(Boolean(data.has_more));
      setOffset(nextOffset);

    } catch (err) {
      setReports([]);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;

    // Initial state already starts in loading mode.
    // Dashboard remounts this page when the internal role changes.
    getInternalReports(limit, 0)
      .then((data) => {
        if (!active) return;

        setReports(data.results || []);
        setHasMore(Boolean(data.has_more));
        setOffset(0);
        setError('');
      })
      .catch((err) => {
        if (!active) return;

        setReports([]);
        setHasMore(false);
        setError(err.message);
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [role, limit]);

  useEffect(() => {
    return () => {
      if (photoUrl) URL.revokeObjectURL(photoUrl);
    };
  }, [photoUrl]);

  async function openReport(id) {
    if (actionLock.current) return;

    actionLock.current = true;
    setBusy(true);
    setError('');
    setMessage('');
    setSelected(null);
    setPhotoUrl('');
    setPhotoError('');
    setCategory('');
    setNote('');

    try {
      const data = await getInternalReport(id);
      setSelected(data.report);

    } catch (err) {
      setError(err.message);
    } finally {
      actionLock.current = false;
      setBusy(false);
    }
  }

  async function showPhoto() {
    if (!selected || actionLock.current) return;

    actionLock.current = true;
    setBusy(true);
    setPhotoError('');

    try {
      const blob = await getInternalReportPhoto(
        selected.id_laporan
      );

      setPhotoUrl(URL.createObjectURL(blob));

    } catch (err) {
      setPhotoError(err.message);
    } finally {
      actionLock.current = false;
      setBusy(false);
    }
  }

  async function handleAction(status) {
    if (!selected || actionLock.current) return;

    setError('');
    setMessage('');

    const requiresNote =
      role === 'admin' || status === 'selesai';

    if (requiresNote && note.trim().length < 10) {
      setError('Catatan minimal 10 karakter.');
      return;
    }

    if (
      role === 'admin' &&
      status === 'menunggu' &&
      !category
    ) {
      setError('Pilih kategori penanganan terlebih dahulu.');
      return;
    }

    const payload = { status };

    if (note.trim()) {
      payload.catatan_penanganan = note.trim();
    }

    if (role === 'admin' && status === 'menunggu') {
      payload.kategori_penanganan = category;
    }

    actionLock.current = true;
    setBusy(true);

    try {
      const data = role === 'admin'
        ? await reviewReport(selected.id_laporan, payload)
        : await updateReportStatus(
            selected.id_laporan,
            payload
          );

      setSelected(previous => ({
        ...previous,
        ...data.report,
      }));
      setNote('');
      setCategory('');
      setMessage('Status laporan berhasil diperbarui.');

      await loadReports(offset);

    } catch (err) {
      setError(err.message);
    } finally {
      actionLock.current = false;
      setBusy(false);
    }
  }

  function binName(id) {
    const bin = bins.find(
      item => String(item.id_tong) === String(id)
    );

    return bin
      ? `${bin.kode_tong} — ${bin.lokasi?.nama_lokasi || 'Lokasi belum tersedia'}`
      : `Tong #${id}`;
  }

  const visibleReports = reports.filter(
    item => filter === 'semua' || item.status === filter
  );

  const canReview =
    role === 'admin' &&
    selected?.status === 'perlu_tinjauan';

  const canHandle =
    ['petugas', 'pengelola'].includes(role) &&
    selected?.assigned_role === role &&
    ['menunggu', 'diproses'].includes(selected?.status);

  return (
    <section className="ir-page">

      <header className="ir-hero">
        <span>SMARTBIN · LAYANAN WARGA</span>
        <h1>Penanganan Laporan Warga</h1>
        <p>
          Kelola laporan berdasarkan tanggung jawab dan
          hak akses pengguna internal.
        </p>
        <strong>Role: {roleLabels[role]}</strong>
      </header>

      <div className="ir-stats">
        {[
          ['Jumlah Laporan (Halaman Ini)', reports.length],
          ['Menunggu Penanganan', reports.filter(r => r.status === 'menunggu').length],
          ['Sedang Diproses', reports.filter(r => r.status === 'diproses').length],
          ['Perlu Tinjauan Admin', reports.filter(r => r.status === 'perlu_tinjauan').length],
          ['Selesai', reports.filter(r => r.status === 'selesai').length],
        ].map(([label, value]) => (
          <div className="ir-stat" key={label}>
            <span>{label}</span>
            <strong>{value}</strong>
          </div>
        ))}
      </div>

      <section className="ir-panel">
        <h2>Daftar Laporan</h2>

        <div className="ir-toolbar">
          <label htmlFor="ir-status-filter">
            Filter Status Laporan
            <SmartBinSelect
              id="ir-status-filter"
              value={filter}
              onChange={setFilter}
              placeholder="Pilih status"
              disabled={loading || busy}
              options={[
                { value: 'semua', label: 'Semua status' },
                ...Object.entries(statuses).map(
                  ([value, label]) => ({ value, label })
                ),
              ]}
            />
          </label>

          <button
            type="button"
            disabled={loading || busy}
            onClick={() => loadReports()}
          >
            Perbarui Daftar
          </button>
        </div>

        {error && (
          <p className="ir-error" role="alert">{error}</p>
        )}

        {message && (
          <p className="ir-success" role="status">
            {message}
          </p>
        )}

        {loading ? (
          <p>Memuat laporan...</p>
        ) : visibleReports.length === 0 ? (
          <p>Belum ada laporan yang sesuai.</p>
        ) : (
          <>
          <div className="ir-table-wrap">
            <table className="ir-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Kategori</th>
                  <th>Tempat Sampah</th>
                  <th>Penanggung Jawab</th>
                  <th>Status</th>
                  <th>Aksi</th>
                </tr>
              </thead>

              <tbody>
                {visibleReports.map(report => (
                  <tr key={report.id_laporan}>
                    <td>#{report.id_laporan}</td>
                    <td>
                      <div className="ir-category-cell">
                        <span>
                          {categories[
                            report.kategori_penanganan ||
                            report.kategori
                          ]}
                        </span>

                        {report.kategori_penanganan &&
                          report.kategori_penanganan !== report.kategori && (
                            <small>
                              Kategori awal: {categories[report.kategori]}
                            </small>
                          )}
                      </div>
                    </td>
                    <td>{binName(report.id_tong)}</td>
                    <td>
                      {roleLabels[report.assigned_role] ||
                        (report.status === 'ditolak'
                          ? 'Admin (Ditolak)'
                          : 'Tinjauan Admin')}
                    </td>
                    <td>
                      <span className={`ir-status ${report.status}`}>
                        {statuses[report.status]}
                      </span>
                    </td>
                    <td>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => openReport(report.id_laporan)}
                      >
                        Lihat Detail
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="ir-mobile-list">

            {visibleReports.map(report => (

              <article
                className="ir-mobile-card"
                key={report.id_laporan}
              >

                <div className="ir-mobile-card-header">

                  <span className="ir-mobile-id">
                    Laporan #{report.id_laporan}
                  </span>

                  <span className={`ir-status ${report.status}`}>
                    {statuses[report.status]}
                  </span>

                </div>

                <div className="ir-category-cell">

                  <span className="ir-mobile-category">
                    {categories[
                      report.kategori_penanganan ||
                      report.kategori
                    ]}
                  </span>

                  {report.kategori_penanganan &&
                    report.kategori_penanganan !== report.kategori && (

                      <small>
                        Kategori awal: {categories[report.kategori]}
                      </small>

                    )}

                </div>

                <div className="ir-mobile-field">

                  <span>Tempat sampah</span>

                  <strong>
                    {binName(report.id_tong)}
                  </strong>

                </div>

                <div className="ir-mobile-field">

                  <span>Penanggung jawab</span>

                  <strong>
                    {roleLabels[report.assigned_role] ||
                      (report.status === 'ditolak'
                        ? 'Admin (Ditolak)'
                        : 'Tinjauan Admin')}
                  </strong>

                </div>

                <button
                  type="button"
                  className="ir-mobile-detail-button"
                  disabled={busy}
                  onClick={() => openReport(report.id_laporan)}
                >
                  Lihat Detail Laporan
                </button>

              </article>

            ))}

          </div>
          </>
        )}

        <div className="ir-pagination">
          <button
            disabled={offset === 0 || loading || busy}
            onClick={() => loadReports(Math.max(0, offset - limit))}
          >
            Sebelumnya
          </button>

          <span>Halaman {Math.floor(offset / limit) + 1}</span>

          <button
            disabled={!hasMore || loading || busy}
            onClick={() => loadReports(offset + limit)}
          >
            Berikutnya
          </button>
        </div>
      </section>

      {selected && (
        <section className="ir-panel">
          <div className="ir-detail-heading">
            <h2>Detail Laporan #{selected.id_laporan}</h2>

            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setSelected(null);
                setPhotoUrl('');
                setError('');
                setMessage('');
              }}
            >
              Tutup
            </button>
          </div>

          <span className={`ir-status ${selected.status}`}>
            {statuses[selected.status]}
          </span>

          <dl className="ir-detail">
            <dt>Tempat sampah</dt>
            <dd>{binName(selected.id_tong)}</dd>

            <dt>Kategori awal</dt>
            <dd>{categories[selected.kategori]}</dd>

            <dt>Kategori penanganan</dt>
            <dd>
              {categories[selected.kategori_penanganan] ||
                (selected.status === 'perlu_tinjauan'
                  ? 'Menunggu tinjauan Admin'
                  : selected.status === 'ditolak'
                    ? 'Tidak diteruskan'
                    : 'Sesuai kategori awal')}
            </dd>

            <dt>Deskripsi laporan</dt>
            <dd>{selected.deskripsi}</dd>

            <dt>Waktu laporan</dt>
            <dd>{formatDate(selected.created_at)}</dd>

            <dt>Pembaruan terakhir</dt>
            <dd>{formatDate(selected.updated_at)}</dd>

            <dt>Catatan penanganan</dt>
            <dd>{selected.catatan_penanganan || 'Belum ada catatan.'}</dd>
          </dl>

          <div className="ir-photo">
            <h3>Lampiran Foto</h3>

            {selected.has_photo === false && (
              <div className="ir-empty-photo">
                <svg
                  width="23"
                  height="23"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <rect x="3" y="3" width="18" height="18" rx="3" />
                  <circle cx="8.5" cy="8.5" r="1.5" />
                  <path d="m3 17 5-5 4 4 3-3 6 6" />
                  <path d="m2 2 20 20" />
                </svg>

                <span>
                  Tidak ada lampiran foto pada laporan ini.
                </span>
              </div>
            )}

            {selected.has_photo !== false && !photoUrl && (
              <button
                type="button"
                disabled={busy}
                onClick={showPhoto}
              >
                Lihat Foto Laporan
              </button>
            )}

            {photoError && <p>{photoError}</p>}

            {photoUrl && (
              <img
                src={photoUrl}
                alt="Dokumentasi laporan warga"
              />
            )}
          </div>

          {(canReview || canHandle) && (
            <div className="ir-handling">
              <h3>Tindakan Penanganan</h3>

              {canReview && (
                <label htmlFor="ir-category-filter">
                  Kategori penanganan
                  <SmartBinSelect
                    id="ir-category-filter"
                    value={category}
                    onChange={setCategory}
                    disabled={busy}
                    placeholder="Pilih kategori penanganan"
                    options={routable.map(value => ({
                      value,
                      label: categories[value],
                    }))}
                  />
                </label>
              )}

              <label>
                Catatan penanganan
                <textarea
                  value={note}
                  disabled={busy}
                  onChange={e => setNote(e.target.value)}
                  maxLength={1000}
                  rows={4}
                  placeholder="Tuliskan catatan penanganan..."
                />
              </label>

              <small>
                Catatan minimal 10 karakter untuk
                penyelesaian dan tinjauan Admin.
              </small>

              <div className="ir-actions">
                {canReview && (
                  <>
                    <button
                      disabled={busy}
                      onClick={() => handleAction('menunggu')}
                    >
                      Teruskan Laporan
                    </button>

                    <button
                      className="ir-danger"
                      disabled={busy}
                      onClick={openRejectDialog}
                    >
                      Tolak Laporan
                    </button>
                  </>
                )}

                {canHandle && selected.status === 'menunggu' && (
                  <button
                    disabled={busy}
                    onClick={() => handleAction('diproses')}
                  >
                    Mulai Penanganan
                  </button>
                )}

                {canHandle && selected.status === 'diproses' && (
                  <button
                    disabled={busy}
                    onClick={() => handleAction('selesai')}
                  >
                    Selesaikan Laporan
                  </button>
                )}
              </div>

              {busy && <p role="status">Memproses permintaan...</p>}
              {error && <p className="ir-error" role="alert">{error}</p>}
            </div>
          )}
        </section>
      )}

      <dialog
        ref={rejectDialogRef}
        className="ir-confirm-dialog"
        aria-labelledby="ir-reject-title"
        aria-describedby="ir-reject-description"
      >
        <div className="ir-confirm-content">

          <div className="ir-confirm-header">

            <span
              className="ir-confirm-icon"
              aria-hidden="true"
            >
              <svg
                width="26"
                height="26"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M10.3 3.8 2 18a2 2 0 0 0 1.7 3h16.6a2 2 0 0 0 1.7-3L13.7 3.8a2 2 0 0 0-3.4 0Z" />
                <path d="M12 9v4" />
                <path d="M12 17h.01" />
              </svg>
            </span>

            <button
              type="button"
              className="ir-confirm-close"
              aria-label="Tutup konfirmasi"
              onClick={closeRejectDialog}
            >
              ×
            </button>

          </div>

          <h2 id="ir-reject-title">
            Tolak Laporan?
          </h2>

          <p id="ir-reject-description">
            Apakah Anda yakin ingin menolak laporan
            #{selected?.id_laporan}?
            Laporan yang telah ditolak tidak dapat
            diteruskan kembali.
          </p>

          <div className="ir-confirm-summary">
            <span>Informasi laporan</span>

            <strong>
              #{selected?.id_laporan} — {
                categories[selected?.kategori]
              }
            </strong>

            <span>Peninjauan oleh Admin</span>
          </div>

          <div className="ir-confirm-actions">

            <button
              type="button"
              className="ir-confirm-cancel"
              onClick={closeRejectDialog}
              autoFocus
            >
              Batal
            </button>

            <button
              type="button"
              className="ir-danger"
              disabled={busy}
              onClick={confirmReject}
            >
              Tolak Laporan
            </button>

          </div>

        </div>
      </dialog>

    </section>
  );
}
