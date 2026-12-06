import { useRef, useState } from 'react';

import {
  previewDailyClustering,
  saveDailyClustering,
  getDailySnapshot,
  publishDailyClustering,
} from '../services/clusteringDailyAdminService';

import DailyAnalysisHistory from './DailyAnalysisHistory';
import SmartBinSelect from './SmartBinSelect';

import './DailyClusteringAdmin.css';


const sources = [
  {
    value: 'gabungan',
    label: 'Semua Tong Sampah',
  },
  {
    value: 'fisik',
    label: 'Tong Sampah Fisik',
  },
  {
    value: 'simulasi',
    label: 'Tong Sampah Virtual',
  },
  {
    value: 'simulasi_lokal',
    label: 'Simulasi Pengujian AI',
  },
];


function todayWIB() {

  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'Asia/Jakarta',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date());

  const get = (type) =>
    parts.find((part) => part.type === type)?.value;

  return `${get('year')}-${get('month')}-${get('day')}`;

}


function yesterdayWIB() {

  const date = new Date(
    `${todayWIB()}T00:00:00Z`
  );

  date.setUTCDate(date.getUTCDate() - 1);

  return date.toISOString().slice(0, 10);

}


function formatNumber(value, digits = 0) {

  if (value === null || value === undefined) {
    return '—';
  }

  const number = Number(value);

  if (!Number.isFinite(number)) {
    return '—';
  }

  return number.toLocaleString('id-ID', {
    maximumFractionDigits: digits,
  });

}


function formatAnalysisDate(value) {

  if (!value) return '—';

  const date = new Date(`${value}T00:00:00Z`);

  if (Number.isNaN(date.getTime())) return value;

  return new Intl.DateTimeFormat('id-ID', {
    timeZone: 'UTC',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(date);

}


function formatDateTime(value) {

  if (!value) return '—';

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return '—';

  return new Intl.DateTimeFormat('id-ID', {
    timeZone: 'Asia/Jakarta',
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date) + ' WIB';

}


function sourceLabel(value) {

  return ({
    fisik: 'Tong fisik',
    simulasi: 'Tong virtual',
    simulasi_lokal: 'Simulasi pengujian',
    gabungan: 'Semua Tong Sampah',
  })[value] || 'Tidak tersedia';

}


function statusLabel(value) {

  return ({
    berhasil: 'Berhasil',
    draft: 'Belum dipublikasikan',
    publikasi_pengujian: 'Sudah dipublikasikan',
    tidak_ada_histori: 'Belum ada histori',
    belum_memenuhi_syarat: 'Belum memenuhi syarat',
    data_tidak_mencukupi: 'Histori belum mencukupi',
    tidak_diproses_kurang_dari_3_tong_eligible:
      'Tong yang memenuhi syarat kurang dari tiga',
    tidak_diproses_fitur_unik_kurang_dari_jumlah_cluster:
      'Variasi fitur belum mencukupi',
  })[value] || value || 'Belum tersedia';

}


function profileClass(item) {

  if (item.Status_Clustering !== 'berhasil') {
    return 'unclustered';
  }

  return ({
    'Keterisian rendah': 'low',
    'Keterisian menengah': 'medium',
    'Keterisian tinggi': 'high',
  })[item.profil_cluster] || 'unclustered';

}



function DailyStatIcon({ type }) {

  const paths = {
    readings: (
      <path d="M3 12h4l3-8 4 16 3-8h4" />
    ),
    bins: (
      <>
        <path d="M3 6h18M8 6V3h8v3M6 6l1 15h10l1-15" />
        <path d="M10 10v7M14 10v7" />
      </>
    ),
    clustered: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="m8 12 3 3 5-6" />
      </>
    ),
    pending: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3 2" />
      </>
    ),
  };

  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[type]}
    </svg>
  );

}


export default function DailyClusteringPanel() {

  const [tanggal, setTanggal] = useState(yesterdayWIB);
  const [sumber, setSumber] = useState('gabungan');

  const [preview, setPreview] = useState(null);
  const [snapshot, setSnapshot] = useState(null);
  const [savedId, setSavedId] = useState(null);
  const [tab, setTab] = useState('new');
  const [historyRefresh, setHistoryRefresh] = useState(0);

  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [reviewed, setReviewed] = useState(false);

  const actionLock = useRef(false);
  const publishDialogRef = useRef(null);
  const publishSelectionRef = useRef(null);

  const active = snapshot || preview;

  const rows = active?.hasil || [];

  const clustered =
    active?.jumlah_terkelompok ??
    active?.jumlah_cluster_berhasil ??
    0;

  const unclustered = rows.length - clustered;

  const analysisStatus =
    active?.status_analisis ?? active?.status;

  const isPublished =
    snapshot?.status_publikasi === 'publikasi_pengujian';

  const canSave = Boolean(
    preview &&
    !snapshot &&
    !savedId &&
    preview.tanggal === tanggal &&
    preview.sumber === sumber &&
    tanggal < todayWIB() &&
    sumber !== 'simulasi_lokal' &&
    !busy
  );

  const isCombinedSnapshot =
    snapshot?.sumber === 'gabungan';

  const canPublish = Boolean(
    snapshot &&
    isCombinedSnapshot &&
    snapshot.status_publikasi === 'draft' &&
    snapshot.status_analisis === 'berhasil' &&
    snapshot.jumlah_terkelompok >= 3 &&
    reviewed &&
    !busy
  );


  function resetResult() {

    setPreview(null);
    setSnapshot(null);
    setSavedId(null);
    setReviewed(false);
    setError('');
    setNotice('');

  }


  async function runAction(name, action) {

    if (actionLock.current) return;

    actionLock.current = true;

    setBusy(name);
    setError('');
    setNotice('');

    try {

      await action();

    } catch (err) {

      setError(
        err.message ||
        'Pengelolaan AI belum dapat diproses.'
      );

    } finally {

      actionLock.current = false;
      setBusy('');

    }

  }


  async function loadSnapshot(id, expected = null) {

    setReviewed(false);
    setSnapshot(null);
    setSavedId(id);

    const detail = await getDailySnapshot(id);

    if (
      expected &&
      (
        detail.tanggal !== expected.tanggal ||
        detail.sumber !== expected.sumber
      )
    ) {

      throw new Error(
        'Snapshot tidak sesuai dengan tanggal atau sumber analisis.'
      );

    }

    setTanggal(detail.tanggal);
    setSumber(detail.sumber);
    setPreview(null);
    setSnapshot(detail);

    return detail;

  }


  function handlePreview() {

    return runAction('preview', async () => {

      resetResult();

      const result = await previewDailyClustering(
        tanggal,
        sumber,
      );

      setPreview(result);

      setNotice(
        sumber === 'simulasi_lokal'
          ? 'Simulasi berhasil dilakukan. Hasil hanya digunakan untuk pengujian.'
          : tanggal >= todayWIB()
            ? 'Analisis sementara berhasil. Hasil dapat disimpan setelah hari analisis berakhir.'
            : 'Analisis berhasil dilakukan. Simpan hasil untuk melihatnya kembali.'
      );

    });

  }


  function handleSave() {

    if (!canSave) return;

    return runAction('save', async () => {

      let id;

      try {

        const saved = await saveDailyClustering(
          tanggal,
          sumber,
        );

        id = saved.id_run;

      } catch (err) {

        if (
          err.status === 409 &&
          err.payload?.status_publikasi ===
            'publikasi_pengujian' &&
          Number.isSafeInteger(err.payload?.id_run) &&
          err.payload.id_run > 0
        ) {

          id = err.payload.id_run;

        } else {

          throw err;

        }

      }

      setSavedId(id);
      setPreview(null);
      setHistoryRefresh((value) => value + 1);

      const detail = await loadSnapshot(id, {
        tanggal,
        sumber,
      });

      if (
        detail.status_publikasi === 'publikasi_pengujian'
      ) {

        setNotice(
          'Hasil analisis ini sudah dipublikasikan dan tidak dapat diubah.'
        );

      } else {

        setNotice(
          detail.sumber === 'gabungan'
            ? 'Hasil analisis tersimpan. Periksa detail sebelum publikasi.'
            : 'Hasil analisis tersimpan untuk evaluasi internal.'
        );

      }

    });

  }


  function handleReview() {

    const id = savedId || snapshot?.id_run;

    if (!id) return;

    return runAction('review', async () => {

      await loadSnapshot(id);

      setNotice(
        'Detail hasil analisis berhasil diperbarui.'
      );

    });

  }


  function handleHistorySelect(id) {

    return runAction('review', async () => {

      resetResult();

      await loadSnapshot(id);

      setNotice(
        'Detail hasil analisis berhasil ditampilkan.'
      );

    });

  }


  function changeTab(nextTab) {

    if (actionLock.current || tab === nextTab) {
      return;
    }

    resetResult();
    setTab(nextTab);

  }


  function openPublishDialog() {

    if (!canPublish || actionLock.current) return;

    const dialog = publishDialogRef.current;

    if (!dialog || dialog.open) return;

    publishSelectionRef.current = {
      id: snapshot.id_run,
      revision: snapshot.revision,
    };

    dialog.showModal();

  }


  function closePublishDialog() {

    publishDialogRef.current?.close();

    publishSelectionRef.current = null;

  }


  function handlePublish() {

    if (!canPublish) return;

    const id = snapshot.id_run;
    const revision = snapshot.revision;

    const selection = publishSelectionRef.current;

    if (
      !selection ||
      selection.id !== id ||
      selection.revision !== revision
    ) {

      closePublishDialog();

      setError(
        'Hasil analisis berubah. Perbarui detail sebelum publikasi.'
      );

      setReviewed(false);

      return;

    }

    closePublishDialog();

    return runAction('publish', async () => {

      setReviewed(false);

      try {

        const published =
          await publishDailyClustering(
            id,
            revision,
          );

        setHistoryRefresh((value) => value + 1);

        await loadSnapshot(id);

        setNotice(
          published.already_published
            ? 'Snapshot sebelumnya sudah dipublikasikan.'
            : 'Publikasi berhasil. Dashboard membaca analisis gabungan terpublikasi terbaru.'
        );

      } catch (err) {

        if (
          err.status === 409 &&
          err.payload?.code === 'publication_source_not_allowed'
        ) {

          setReviewed(false);

          throw new Error(
            'Hanya analisis Semua Tong Sampah yang dapat dipublikasikan.',
            { cause: err }
          );

        }

        if (err.status === 409) {

          setSnapshot(null);

          throw new Error(
            'Hasil analisis telah berubah. Perbarui detail sebelum publikasi.',
            { cause: err }
          );

        }

        // If a response is lost, require a fresh read.
        // Do not blindly repeat a write request.

        setSnapshot(null);

        throw err;

      }

    });

  }


  return (

    <div className="daily-admin-ai">

      <div className="daily-admin-note">

        <strong>Mode pengujian.</strong>
        {' '}Hasil belum digunakan sebagai dasar keputusan
        pengangkutan operasional.

      </div>

      <div
        className="daily-admin-tabs"
        role="group"
        aria-label="Pilihan pengelolaan analisis"
      >

        <button
          type="button"
          aria-pressed={tab === 'new'}
          className={tab === 'new' ? 'active' : ''}
          disabled={Boolean(busy)}
          onClick={() => changeTab('new')}
        >
          Analisis Baru
        </button>

        <button
          type="button"
          aria-pressed={tab === 'history'}
          className={tab === 'history' ? 'active' : ''}
          disabled={Boolean(busy)}
          onClick={() => changeTab('history')}
        >
          Riwayat Analisis
        </button>

      </div>

      {tab === 'new' && (

        <>

          <div className="daily-history-heading">

            <div>

              <h3>Jalankan Analisis Baru</h3>

              <p>
                Pilih jenis tong sampah dan tanggal
                yang ingin dianalisis.
              </p>

            </div>

          </div>

      <div className="daily-admin-form">

        <label htmlFor="daily-ai-source">

          <span>Jenis tong sampah</span>

          <SmartBinSelect
            id="daily-ai-source"
            value={sumber}
            options={sources}
            placeholder="Pilih jenis tong sampah"
            disabled={Boolean(busy)}
            onChange={(value) => {
              setSumber(value);
              resetResult();
            }}
          />

        </label>

        <label>

          <span>Tanggal analisis (WIB)</span>

          <input
            type="date"
            value={tanggal}
            max={todayWIB()}
            disabled={Boolean(busy)}
            onChange={(event) => {
              setTanggal(event.target.value);
              resetResult();
            }}
          />

        </label>

        <button
          type="button"
          className="daily-admin-btn primary"
          disabled={
            Boolean(busy) ||
            !tanggal ||
            tanggal > todayWIB()
          }
          onClick={handlePreview}
        >
          {busy === 'preview'
            ? 'Memproses analisis...'
            : 'Jalankan Analisis'}
        </button>

      </div>

      {sumber === 'simulasi_lokal' && (

        <div className="daily-admin-note">

          Simulasi pengujian hanya untuk analisis sementara dan tidak
          dapat disimpan atau dipublikasikan.

        </div>

      )}

      {['fisik', 'simulasi'].includes(sumber) && (

        <div className="daily-admin-note">
          Analisis khusus jenis tong dapat disimpan
          untuk evaluasi internal. Publikasi dashboard
          hanya tersedia untuk analisis Semua Tong Sampah.
        </div>

      )}

      {tanggal === todayWIB() && (

        <div className="daily-admin-note">

          Histori hari ini belum berakhir.
          Penyimpanan tersedia setelah hari analisis selesai.

        </div>

      )}

        </>

      )}

      {tab === 'history' && (

        <DailyAnalysisHistory
          onSelect={handleHistorySelect}
          busy={Boolean(busy)}
          refreshKey={historyRefresh}
        />

      )}

      {error && (

        <div
          className="daily-admin-message error"
          role="alert"
        >
          {error}
        </div>

      )}

      {notice && (

        <div
          className="daily-admin-message success"
          role="status"
        >
          {notice}
        </div>

      )}

      {savedId && !snapshot && (

        <div className="daily-admin-note">

          <p>Detail hasil analisis perlu diperbarui.</p>

          <button
            type="button"
            className="daily-admin-btn secondary"
            disabled={Boolean(busy)}
            onClick={handleReview}
          >
            Perbarui Detail
          </button>

        </div>

      )}

      {active && (

        <section className="daily-admin-results">

          <div className="daily-admin-result-heading">

            <div>

              <h3>
                {snapshot
                  ? 'Detail Hasil Analisis'
                  : 'Hasil Analisis Sementara'}
              </h3>

              <p>
                {formatAnalysisDate(active.tanggal)}
                {' · '}
                {sourceLabel(active.sumber)}
              </p>

            </div>

            <span className={
              `daily-admin-status ${
                isPublished
                  ? 'published'
                  : snapshot ? 'draft' : 'preview'
              }`
            }>

              {snapshot
                ? (
                      isPublished && !isCombinedSnapshot
                        ? 'Publikasi terdahulu'
                        : statusLabel(snapshot.status_publikasi)
                    )
                : 'Belum disimpan'}

            </span>

          </div>

          <div className="daily-admin-stats">

            {[
              {
                label: 'Jumlah pembacaan',
                value: formatNumber(active.jumlah_pembacaan),
                icon: 'readings',
                color: 'green',
              },
              {
                label: 'Total tong',
                value: rows.length,
                icon: 'bins',
                color: 'green-light',
              },
              {
                label: 'Terkelompok',
                value: clustered,
                icon: 'clustered',
                color: 'orange',
              },
              {
                label: 'Belum terkelompok',
                value: unclustered,
                icon: 'pending',
                color: 'yellow',
              },
            ].map((item) => (

              <div
                className="stat-card daily-ai-stat"
                key={item.label}
              >
                <div className={`stat-icon ${item.color}`}>
                  <DailyStatIcon type={item.icon} />
                </div>

                <span>{item.label}</span>
                <strong>{item.value}</strong>
              </div>

            ))}

          </div>

          <div className="daily-ai-distribution">

            <h3>Distribusi Profil Keterisian</h3>

            <div className="daily-ai-distribution-grid">

              {[
                {
                  name: 'Keterisian rendah',
                  tone: 'low',
                },
                {
                  name: 'Keterisian menengah',
                  tone: 'medium',
                },
                {
                  name: 'Keterisian tinggi',
                  tone: 'high',
                },
              ].map((group) => {

                const count = rows.filter(
                  (item) =>
                    item.Status_Clustering === 'berhasil' &&
                    item.profil_cluster === group.name
                ).length;

                return (
                  <div
                    className={`daily-ai-group ${group.tone}`}
                    key={group.name}
                  >
                    <span>{group.name}</span>
                    <strong>{count}</strong>
                    <small>
                      {clustered > 0
                        ? `${formatNumber(
                            count / clustered * 100,
                            2
                          )}% dari tong terkelompok`
                        : 'Belum ada tong terkelompok'}
                    </small>
                  </div>
                );

              })}

            </div>

          </div>

          <div className="daily-admin-metadata">

            <p>
              <strong>Status analisis:</strong>
              {' '}{statusLabel(analysisStatus)}
            </p>

            {snapshot && (

              <>

                <p>
                  <strong>Versi model:</strong>
                  {' '}{snapshot.versi_model}
                </p>

                <p>
                  <strong>Waktu analisis:</strong>
                  {' '}
                  {formatDateTime(snapshot.waktu_analisis)}
                </p>

                {isPublished && (

                  <p>
                    <strong>Waktu publikasi:</strong>
                    {' '}
                    {formatDateTime(
                      snapshot.waktu_publikasi
                    )}
                  </p>

                )}

              </>

            )}

          </div>

          <h3 className="daily-ai-detail-title">
            Detail Setiap Tong
          </h3>

          <div className="daily-admin-table-wrap">

            <table className="daily-admin-table">

              <thead>

                <tr>
                  <th>Tong</th>
                  <th>Sumber</th>
                  <th>Profil AI</th>
                  <th>Rata-rata Keterisian</th>
                  <th>Durasi Histori Valid</th>
                  <th>Interval valid</th>
                </tr>

              </thead>

              <tbody>

                {rows.map((item) => (

                  <tr key={item.Container_ID}>

                    <td>
                      <strong>
                        {item.Container_ID}
                      </strong>
                    </td>

                    <td>
                      {sourceLabel(item.Sumber_Data)}
                    </td>

                    <td>

                      <span className={
                        `daily-admin-profile ${
                          profileClass(item)
                        }`
                      }>

                        {item.profil_cluster ||
                          statusLabel(
                            item.Status_Clustering
                          )}

                      </span>

                    </td>

                    <td>
                      {item.Rata_rata_Fill_Waktu == null
                        ? '—'
                        : `${formatNumber(
                            item.Rata_rata_Fill_Waktu,
                            2
                          )}%`}
                    </td>

                    <td>
                      {formatNumber(
                        item.Total_Durasi_Valid_Jam,
                        2
                      )} jam
                    </td>

                    <td>
                      {formatNumber(
                        item.Jumlah_Interval_Valid
                      )}
                    </td>

                  </tr>

                ))}

                {!rows.length && (

                  <tr>
                    <td colSpan={6}>
                      Belum tersedia hasil analisis.
                    </td>
                  </tr>

                )}

              </tbody>

            </table>

          </div>


          <div className="daily-ai-mobile-details">

            {rows.map((item) => {

              const value = item.Rata_rata_Fill_Waktu;

              const hasValue =
                value !== null &&
                value !== undefined &&
                Number.isFinite(Number(value));

              return (

                <article
                  key={item.Container_ID}
                  className={`daily-ai-bin ${profileClass(item)}`}
                >

                  <div className="daily-ai-bin-heading">

                    <div>
                      <strong>{item.Container_ID}</strong>
                      <small>{sourceLabel(item.Sumber_Data)}</small>
                    </div>

                    <span
                      className={`daily-admin-profile ${profileClass(item)}`}
                    >
                      {item.profil_cluster ||
                        statusLabel(item.Status_Clustering)}
                    </span>

                  </div>

                  <div className="daily-ai-fill-label">
                    <span>Rata-rata keterisian</span>
                    <strong>
                      {hasValue
                        ? `${formatNumber(value, 2)}%`
                        : '—'}
                    </strong>
                  </div>

                  {hasValue && (

                    <div className="daily-ai-fill-track">

                      <div
                        style={{
                          width: `${Math.max(
                            0,
                            Math.min(100, Number(value))
                          )}%`,
                        }}
                      />

                    </div>

                  )}

                  <div className="daily-ai-bin-meta">
                    <span>
                      Histori valid:
                      {' '}
                      {formatNumber(
                        item.Total_Durasi_Valid_Jam,
                        2
                      )} jam
                    </span>

                    <span>
                      {formatNumber(item.Jumlah_Interval_Valid)}
                      {' '}interval valid
                    </span>
                  </div>

                </article>

              );

            })}

            {!rows.length && (
              <p>Belum tersedia hasil analisis.</p>
            )}

          </div>

          {preview && (

            <p className="daily-admin-help">
              {sumber === 'simulasi_lokal'
                ? 'Hasil simulasi bersifat sementara dan tidak dapat disimpan atau dipublikasikan.'
                : tanggal >= todayWIB()
                  ? 'Hasil hari ini masih sementara. Penyimpanan tersedia setelah hari analisis berakhir.'
                  : 'Simpan hasil agar dapat dilihat kembali melalui Riwayat Analisis. Sistem akan menghitung ulang data saat penyimpanan.'}
            </p>

          )}

          {snapshot && !isPublished && !isCombinedSnapshot && (

            <div className="daily-admin-note">
              Hasil tersimpan untuk evaluasi internal.
              Hanya analisis Semua Tong Sampah yang
              dapat dipublikasikan ke dashboard umum.
            </div>

          )}

          {snapshot && !isPublished && isCombinedSnapshot && (

            <>

              <label className="daily-admin-review">

                <input
                  type="checkbox"
                  checked={reviewed}
                  disabled={
                    Boolean(busy) ||
                    snapshot.status_analisis !== 'berhasil'
                  }
                  onChange={(event) =>
                    setReviewed(event.target.checked)
                  }
                />

                <span>
                  Saya telah memeriksa hasil analisis
                  tersimpan dan menyetujui publikasi
                  sebagai hasil pengujian.
                </span>

              </label>

              {snapshot.status_analisis !== 'berhasil' && (

                <div className="daily-admin-note">
                  Hasil analisis belum memenuhi syarat publikasi.
                </div>

              )}

            </>

          )}

          <div className={
            `daily-admin-actions ${
              !snapshot || isPublished || !isCombinedSnapshot
                ? 'single-action'
                : ''
            }`
          }>

            {!snapshot && (

              <button
                type="button"
                className="daily-admin-btn primary"
                disabled={!canSave}
                onClick={handleSave}
              >
                {busy === 'save'
                  ? 'Menyimpan...'
                  : 'Simpan Hasil Analisis'}
              </button>

            )}

            {snapshot && (

              <button
                type="button"
                className="daily-admin-btn secondary"
                disabled={Boolean(busy)}
                onClick={handleReview}
              >
                Perbarui Detail
              </button>

            )}

            {snapshot && !isPublished && isCombinedSnapshot && (

            <button
              type="button"
              className="daily-admin-btn primary"
              disabled={!canPublish}
              onClick={openPublishDialog}
            >

              {busy === 'publish'
                ? 'Mempublikasikan...'
                : isPublished
                  ? 'Sudah Dipublikasikan'
                  : 'Publikasikan Hasil'}

            </button>

            )}

          </div>

          {isPublished && (

            <p className="daily-admin-help">
              Hasil yang sudah dipublikasikan tidak dapat diubah.
              {' '}
              {isCombinedSnapshot
                ? 'Dashboard publik membaca analisis gabungan terpublikasi terbaru.'
                : 'Hasil ini merupakan histori publikasi pengujian sebelumnya dan tidak ditampilkan pada dashboard umum.'}
            </p>

          )}

        </section>

      )}


      <dialog
        ref={publishDialogRef}
        className="daily-publish-dialog"
        aria-labelledby="daily-publish-title"
        aria-describedby="daily-publish-description"
        onClose={() => {
          publishSelectionRef.current = null;
        }}
        onCancel={() => {
          publishSelectionRef.current = null;
        }}
        onClick={(event) => {
          if (event.target === event.currentTarget) {
            closePublishDialog();
          }
        }}
      >

        <div className="daily-publish-content">

          <div className="daily-publish-header">

            <div
              className="daily-publish-icon"
              aria-hidden="true"
            >

              <svg
                width="27"
                height="27"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M12 16V3" />
                <path d="m7 8 5-5 5 5" />
                <path d="M4 15v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5" />
              </svg>

            </div>

            <button
              type="button"
              className="daily-publish-close"
              aria-label="Tutup konfirmasi publikasi"
              onClick={closePublishDialog}
            >

              <svg
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                aria-hidden="true"
              >
                <path d="m6 6 12 12M18 6 6 18" />
              </svg>

            </button>

          </div>

          <div className="daily-publish-intro">

            <span>KONFIRMASI PUBLIKASI</span>

            <h2 id="daily-publish-title">
              Publikasikan hasil analisis?
            </h2>

            <p id="daily-publish-description">
              Pastikan hasil analisis sudah diperiksa sebelum
              melakukan publikasi sebagai hasil pengujian.
            </p>

          </div>

          {snapshot && (

            <div className="daily-publish-summary">

              <div className="daily-publish-summary-row">

                <span>Tanggal analisis</span>

                <strong>
                  {formatAnalysisDate(snapshot.tanggal)}
                </strong>

              </div>

              <div className="daily-publish-summary-row">

                <span>Jenis tong sampah</span>

                <strong>
                  {sources.find(
                    (item) => item.value === snapshot.sumber
                  )?.label || sourceLabel(snapshot.sumber)}
                </strong>

              </div>

              <div className="daily-publish-stats">

                {[
                  {
                    label: 'Total tong',
                    value: snapshot.jumlah_tong,
                  },
                  {
                    label: 'Terkelompok',
                    value: snapshot.jumlah_terkelompok,
                  },
                  {
                    label: 'Belum terkelompok',
                    value: snapshot.jumlah_belum_terkelompok,
                  },
                ].map((item) => (

                  <div key={item.label}>

                    <strong>{item.value}</strong>
                    <span>{item.label}</span>

                  </div>

                ))}

              </div>

            </div>

          )}

          <div className="daily-publish-warning">

            <svg
              width="21"
              height="21"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              aria-hidden="true"
            >
              <circle cx="12" cy="12" r="9" />
              <path d="M12 11v5M12 7h.01" />
            </svg>

            <div>

              <strong>Publikasi hasil pengujian</strong>

              <p>
                Hasil yang sudah dipublikasikan tidak dapat
                diubah dan belum digunakan untuk keputusan
                pengangkutan operasional.
              </p>

            </div>

          </div>

          <div className="daily-publish-actions">

            <button
              type="button"
              className="daily-admin-btn secondary"
              onClick={closePublishDialog}
              autoFocus
            >
              Batal
            </button>

            <button
              type="button"
              className="daily-admin-btn primary"
              disabled={!canPublish}
              onClick={handlePublish}
            >
              Ya, Publikasikan
            </button>

          </div>

        </div>

      </dialog>

      {busy && (

        <p
          className="daily-admin-help"
          role="status"
          aria-live="polite"
        >
          Permintaan sedang diproses...
        </p>

      )}

    </div>

  );

}
