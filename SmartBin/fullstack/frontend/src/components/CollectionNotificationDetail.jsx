import { useEffect, useRef } from 'react';


const collectionDateFormatter = new Intl.DateTimeFormat(
  'id-ID',
  {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'Asia/Jakarta',
  }
);

const timestampFormatter = new Intl.DateTimeFormat(
  'id-ID',
  {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZone: 'Asia/Jakarta',
  }
);


function formatCollectionDate(value) {
  if (!value) return '—';

  const date = new Date(
    `${value}T00:00:00Z`
  );

  return Number.isFinite(date.getTime())
    ? collectionDateFormatter.format(date)
    : '—';
}


function formatTimestamp(value) {
  if (!value) return '—';

  const date = new Date(value);

  return Number.isFinite(date.getTime())
    ? `${timestampFormatter.format(date)} WIB`
    : '—';
}


export default function CollectionNotificationDetail({

  notification,
  role,
  busy,
  marking,
  mutationError,
  onMarkRead,
  onRefresh,
  onBack,

}) {

  const attempted = useRef(false);

  const headingRef = useRef(null);

  const notificationId =
    notification?.id_notifikasi;

  const alreadyRead =
    notification?.sudah_dibaca === true;


  useEffect(() => {
    headingRef.current?.focus();
  }, []);


  useEffect(() => {

    if (
      !notificationId ||
      alreadyRead ||
      busy ||
      attempted.current
    ) {
      return;
    }

    // One automatic attempt after detail is committed.
    // Busy requests defer the attempt until the store is idle.

    attempted.current = true;

    void onMarkRead(notificationId);

  }, [
    notificationId,
    alreadyRead,
    busy,
    onMarkRead,
  ]);


  if (!notification) {

    return (
      <div className="sb-cn-detail">

        <h3
          ref={headingRef}
          tabIndex={-1}
        >
          Detail notifikasi
        </h3>

        <p className="sb-cn-message">
          Detail tidak tersedia pada daftar terbaru.
          Silakan kembali ke daftar notifikasi.
        </p>

        <button
          type="button"
          className="sb-cn-action"
          onClick={onBack}
        >
          Kembali ke daftar
        </button>

      </div>
    );
  }


  const followUp = role === 'pengelola'
    ? 'Lakukan koordinasi dengan Petugas untuk memeriksa pelaksanaan pengangkutan dan kelengkapan pencatatan sesuai prosedur.'
    : 'Periksa pelaksanaan pengangkutan dan pastikan pencatatan konfirmasi dilakukan sesuai prosedur.';


  return (
    <div className="sb-cn-detail">

      <button
        type="button"
        className="sb-cn-back"
        onClick={onBack}
      >
        <span aria-hidden="true">←</span>
        Kembali ke daftar
      </button>

      <div className="sb-cn-detail-heading">

        <span className="sb-cn-type-label">
          NOTIFIKASI PENGANGKUTAN
        </span>

        <h3
          ref={headingRef}
          tabIndex={-1}
        >
          {notification.judul}
        </h3>

        <p>{notification.pesan}</p>

      </div>

      <dl className="sb-cn-detail-fields">

        <div>
          <dt>Kode tong</dt>
          <dd>{notification.kode_tong}</dd>
        </div>

        <div>
          <dt>Jenis tong</dt>
          <dd>Fisik</dd>
        </div>

        <div>
          <dt>Tanggal pengangkutan</dt>
          <dd>
            {formatCollectionDate(
              notification.tanggal_pengangkutan
            )}
          </dd>
        </div>

        <div>
          <dt>Notifikasi diterima</dt>
          <dd>
            {formatTimestamp(
              notification.waktu_notifikasi
            )}
          </dd>
        </div>

        <div>
          <dt>Status konfirmasi</dt>
          <dd>
            <span className="sb-cn-missed">
              Terlewat
            </span>
          </dd>
        </div>

        <div>
          <dt>Status baca</dt>
          <dd aria-live="polite">
            {alreadyRead
              ? 'Sudah dibaca'
              : marking
                ? 'Menyimpan...'
                : 'Belum dibaca'}
          </dd>
        </div>

        {alreadyRead && (
          <div>
            <dt>Waktu dibaca</dt>
            <dd>
              {formatTimestamp(
                notification.waktu_dibaca
              )}
            </dd>
          </div>
        )}

      </dl>

      {!alreadyRead && busy && (
        <p
          className="sb-cn-message"
          role="status"
        >
          {marking
            ? 'Menyimpan status baca notifikasi...'
            : 'Menunggu proses notifikasi yang sedang berlangsung.'}
        </p>
      )}

      {mutationError && (
        <div
          className="sb-cn-error"
          role="alert"
        >
          <p>{mutationError}</p>

          {!alreadyRead && (
            <button
              type="button"
              className="sb-cn-action"
              disabled={busy}
              onClick={() => {
                void onMarkRead(notificationId);
              }}
            >
              Coba kembali
            </button>
          )}
        </div>
      )}

      {!alreadyRead && !busy && !mutationError && (
        <button
          type="button"
          className="sb-cn-action"
          onClick={() => {
            attempted.current = true;
            void onMarkRead(notificationId);
          }}
        >
          Tandai sudah dibaca
        </button>
      )}

      <section className="sb-cn-information">

        <h4>Informasi</h4>

        <p>
          Belum terdapat konfirmasi pengangkutan
          yang tercatat pada tanggal tersebut.
          Kondisi ini tidak secara otomatis
          menunjukkan bahwa pengangkutan belum
          dilakukan.
        </p>

      </section>

      <section className="sb-cn-information">

        <h4>Tindak lanjut</h4>

        <p>{followUp}</p>

      </section>

      <button
        type="button"
        className="sb-cn-secondary-action"
        disabled={busy}
        onClick={() => void onRefresh()}
      >
        Perbarui status
      </button>

    </div>
  );
}
