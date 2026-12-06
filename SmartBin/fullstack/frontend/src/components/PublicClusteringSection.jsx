import { useEffect, useState } from 'react';

import {
  getDailyPublicClustering,
} from '../services/clusteringDailyPublicService';

import './PublicDailyClustering.css';

const PROFILE_STYLES = [
  'low',
  'medium',
  'high',
];

const CIRCUMFERENCE = 2 * Math.PI * 48;

function formatNumber(value, digits = 2) {

  if (
    value === null ||
    value === undefined ||
    !Number.isFinite(Number(value))
  ) {
    return '—';
  }

  return Number(value).toLocaleString(
    'id-ID',
    {
      maximumFractionDigits: digits,
    }
  );
}

function formatDate(value) {

  if (!value) return 'Belum tersedia';

  const date = new Date(`${value}T00:00:00+07:00`);

  if (Number.isNaN(date.getTime())) {
    return 'Belum tersedia';
  }

  return new Intl.DateTimeFormat(
    'id-ID',
    {
      day: 'numeric',
      month: 'long',
      year: 'numeric',
      timeZone: 'Asia/Jakarta',
    }
  ).format(date);
}

function sourceLabel(item) {

  return item.sumber_data === 'simulasi'
    ? 'Virtual · Simulasi'
    : 'Fisik · Data sensor';
}

function readinessLabel(item) {

  if (
    item.status_clustering ===
    'data_tidak_mencukupi'
  ) {
    return 'Histori valid belum mencukupi';
  }

  return 'Persyaratan clustering belum terpenuhi';
}

function DonutCard({
  group,
  available,
  selected,
  onSelect,
}) {

  const percentage = available
    ? Number(group.persentase)
    : 0;

  const theme = PROFILE_STYLES[group.cluster_id];

  return (
    <button
      type="button"
      className={[
        'daily-donut-card',
        theme,
        selected ? 'is-selected' : '',
      ].join(' ')}
      aria-expanded={selected}
      aria-controls="daily-cluster-details"
      disabled={!available}
      onClick={onSelect}
    >

      <span className="daily-donut-title">
        {group.profil_cluster}
      </span>

      <svg
        className="daily-donut-svg"
        viewBox="0 0 128 128"
        aria-hidden="true"
      >

        <circle
          className="daily-donut-track"
          cx="64"
          cy="64"
          r="48"
          fill="none"
          strokeWidth="11"
        />

        {percentage > 0 && (
          <circle
            className="daily-donut-value"
            cx="64"
            cy="64"
            r="48"
            fill="none"
            strokeWidth="11"
            strokeLinecap={
              percentage === 100
                ? 'butt'
                : 'round'
            }
            strokeDasharray={
              `${CIRCUMFERENCE * percentage / 100} ${CIRCUMFERENCE}`
            }
            transform="rotate(-90 64 64)"
          />
        )}

        <text
          className="daily-donut-number"
          x="64"
          y="62"
          textAnchor="middle"
        >
          {available ? group.jumlah_tong : '—'}
        </text>

        <text
          className="daily-donut-caption"
          x="64"
          y="81"
          textAnchor="middle"
        >
          Tong sampah
        </text>

      </svg>

      <span className="daily-donut-percentage">
        {available
          ? `${formatNumber(group.persentase)}%`
          : '—'}
      </span>

      <span className="daily-donut-description">
        Proporsi tong terkelompok
      </span>

      <span className="daily-donut-action">
        {selected
          ? 'Tutup detail'
          : 'Lihat detail'}
        <span aria-hidden="true">
          {selected ? '↑' : '›'}
        </span>
      </span>

    </button>
  );
}

export default function PublicClusteringSection() {

  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {

    const controller = new AbortController();

    let timer;

    async function refresh() {

      try {

        const result =
          await getDailyPublicClustering({
            signal: controller.signal,
          });

        if (!controller.signal.aborted) {

          setOverview(result);
          setError('');

          if (!result.tersedia) {
            setSelected(null);
          }
        }

      } catch (err) {

        if (!controller.signal.aborted) {
          setError(
            err.message ||
            'Ringkasan AI belum dapat ditampilkan.'
          );
        }

      } finally {

        if (!controller.signal.aborted) {

          setLoading(false);

          timer = setTimeout(refresh, 60000);
        }
      }
    }

    refresh();

    return () => {
      controller.abort();
      clearTimeout(timer);
    };

  }, [refreshKey]);

  const available = overview?.tersedia === true;

  const groups = overview?.kelompok
    ? [...overview.kelompok].sort(
        (a, b) => a.cluster_id - b.cluster_id
      )
    : [
        {
          cluster_id: 0,
          profil_cluster: 'Keterisian rendah',
        },
        {
          cluster_id: 1,
          profil_cluster: 'Keterisian menengah',
        },
        {
          cluster_id: 2,
          profil_cluster: 'Keterisian tinggi',
        },
      ];

  const activeGroup = available
    ? groups.find(
        group => group.cluster_id === selected
      )
    : null;

  return (

    <section className="daily-clustering-overview">

      <div className="daily-clustering-heading">

        <div>

          <span className="daily-clustering-eyebrow">
            SMARTBIN INTELLIGENCE
          </span>

          <h2>Analisis AI Clustering</h2>

          <p>
            Pengelompokan pola keterisian tong sampah
            berdasarkan histori sensor harian.
          </p>

        </div>

        <span className="daily-clustering-mode">
          Mode pengujian
        </span>

      </div>

      {loading && (

        <p role="status" className="daily-cluster-notice">
          Memuat hasil analisis AI...
        </p>

      )}

      {error && (

        <div
          className="daily-cluster-error"
          role="alert"
        >

          <span>
            {error}
            {overview && (
              ' Data terakhir yang berhasil dimuat tetap ditampilkan.'
            )}
          </span>

          <button
            type="button"
            onClick={() => {
              setLoading(true);
              setRefreshKey(value => value + 1);
            }}
          >
            Coba lagi
          </button>

        </div>

      )}

      {available && (

        <div className="daily-clustering-meta">

          <span>
            Periode analisis: <strong>
              {formatDate(overview.tanggal_analisis)}
            </strong>
          </span>

          <span>
            <strong>
              {formatNumber(
                overview.jumlah_pembacaan, 0
              )}
            </strong> pembacaan
          </span>

          <span>
            <strong>
              {overview.jumlah_terkelompok}
              /{overview.jumlah_tong}
            </strong> tong terkelompok
          </span>

        </div>

      )}

      {available && (
        <p className="daily-clustering-publication-info">
          Menampilkan hasil analisis harian terbaru
          yang telah dipublikasikan oleh Admin.
        </p>
      )}

      {!available && !loading && !error && (

        <p className="daily-cluster-notice">
          Belum ada hasil analisis harian
          yang dipublikasikan.
        </p>

      )}


      {available && (
        <p className="daily-clustering-source-summary">
          <strong>Sumber hasil terkelompok:</strong>
          {' '}
          {groups.reduce(
            (total, group) => total +
              group.lokasi.filter(
                item => item.sumber_data === 'simulasi'
              ).length,
            0
          )} tong virtual (simulasi)
          {' · '}
          {groups.reduce(
            (total, group) => total +
              group.lokasi.filter(
                item => item.sumber_data === 'fisik'
              ).length,
            0
          )} tong fisik.
        </p>
      )}

      <div className="daily-donut-grid">

        {groups.map(group => (

          <DonutCard
            key={group.cluster_id}
            group={group}
            available={available}
            selected={selected === group.cluster_id}
            onSelect={() => {
              setSelected(current =>
                current === group.cluster_id
                  ? null
                  : group.cluster_id
              );
            }}
          />

        ))}

      </div>

      {activeGroup && (

        <div
          id="daily-cluster-details"
          className={
            `daily-cluster-details ${
              PROFILE_STYLES[activeGroup.cluster_id]
            }`
          }
        >

          <div className="daily-detail-heading">

            <div>

              <h3>
                {activeGroup.profil_cluster}
              </h3>

              <p>
                {activeGroup.jumlah_tong} tong
                dalam kelompok ini
              </p>

            </div>

            <button
              type="button"
              onClick={() => setSelected(null)}
              aria-label="Tutup detail kelompok"
            >
              Tutup ×
            </button>

          </div>

          <div className="daily-detail-list">

            {activeGroup.lokasi.map(item => (

              <article
                key={item.id_tong}
                className="daily-location-card"
              >

                <div className="daily-location-heading">

                  <div>

                    <strong>
                      {item.nama_lokasi}
                    </strong>

                    <span>
                      {item.kode_tong}
                    </span>

                  </div>

                  <span className="daily-source-label">
                    {sourceLabel(item)}
                  </span>

                </div>

                <div className="daily-fill-row">

                  <span>
                    Rata-rata keterisian harian
                  </span>

                  <strong>
                    {formatNumber(
                      item.rata_rata_fill_waktu
                    )}%
                  </strong>

                </div>

                <div className="daily-fill-track">

                  <div
                    className="daily-fill-value"
                    style={{
                      width: `${
                        Number(
                          item.rata_rata_fill_waktu
                        )
                      }%`,
                    }}
                  />

                </div>

                <small>
                  Durasi histori valid:
                  {' '}
                  {formatNumber(item.durasi_valid_jam)}
                  {' '}jam
                </small>

              </article>

            ))}

          </div>

        </div>

      )}

      {available &&
        overview.belum_terkelompok.length > 0 && (

        <div className="daily-unclustered">

          <strong>
            {overview.jumlah_belum_terkelompok}
            {' '}tong belum terkelompok
          </strong>

          {overview.belum_terkelompok.map(item => (

            <div
              key={item.id_tong}
              className="daily-unclustered-row"
            >

              <div>

                <strong>{item.nama_lokasi}</strong>

                <span>
                  {item.kode_tong}
                  {' · '}
                  {sourceLabel(item)}
                </span>

              </div>

              <div>

                <span>{readinessLabel(item)}</span>

                <small>
                  Durasi valid:
                  {' '}
                  {formatNumber(
                    item.durasi_valid_jam
                  )} jam
                </small>

              </div>

            </div>

          ))}

        </div>

      )}

      <p className="daily-clustering-footer">

        Profil keterisian merupakan pengelompokan relatif
        berdasarkan histori, bukan kondisi sensor saat ini.
        Hasil pengujian fisik maupun simulasi belum
        tervalidasi untuk keputusan operasional.

      </p>

    </section>
  );
}
