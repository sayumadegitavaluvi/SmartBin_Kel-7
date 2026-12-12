import './Collection.css';
import {
  useId,
  useRef,
  useState,
  useSyncExternalStore,
} from 'react';

import {
  confirmCollection,
  getCollectionHistory,
} from '../services/collectionService.js';

import {
  canConfirmCollection,
  getCollectionDate,
  isCollectionActor,
  getCollectionStateKey,
  readCollectionState,
  writeCollectionState,
  beginCollectionSubmission,
  clearCollectionState,
  subscribeCollectionStates,
} from '../utils/collectionLifecycle.js';







function formatFullness(value) {
  if (
    typeof value !== 'number' ||
    !Number.isFinite(value)
  ) {
    return 'Belum tersedia';
  }

  return `${new Intl.NumberFormat('id-ID', {
    maximumFractionDigits: 2,
  }).format(value)}%`;
}


function formatConfirmationTime(value) {
  if (!value) return 'Waktu belum tersedia';

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return 'Waktu belum tersedia';
  }

  return `${date.toLocaleString('id-ID', {
    timeZone: 'Asia/Jakarta',
    dateStyle: 'medium',
    timeStyle: 'short',
  })} WIB`;
}


function CollectionConfirmationForm({
  bin,
  role,
  userId,
  nowMs,
  disabled = false,
}) {
  const formId = useId();
  const requestLock = useRef(false);

  const [open, setOpen] = useState(false);
  const [note, setNote] = useState('');
  const [agreed, setAgreed] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [checking, setChecking] = useState(false);
  const [manualRecoveryOpen, setManualRecoveryOpen] =
    useState(false);
  const [recoveryMessage, setRecoveryMessage] = useState('');

  const today = getCollectionDate(nowMs);
  const binId = bin.id_tong;

  const previousDate = getCollectionDate(
    new Date(`${today}T00:00:00+07:00`).getTime()
      - 1000
  );

  const snapshot = useSyncExternalStore(
    subscribeCollectionStates,

    () => JSON.stringify({
      current: readCollectionState(
        userId,
        binId,
        today
      ),

      previous: readCollectionState(
        userId,
        binId,
        previousDate
      ),
    }),

    () => '{"current":null,"previous":null}'
  );

  const records = JSON.parse(snapshot);
  const current = records.current;
  const previous = records.previous;

  const confirmedToday = current?.status === 'confirmed';
  const duplicateToday = current?.status === 'duplicate';

  const confirmation = confirmedToday
    ? {
        waktu_konfirmasi: current.confirmedAt,
      }
    : null;

  const unresolvedPrevious = (
    previous?.status === 'pending' ||
    previous?.status === 'uncertain'
  );

  const pending = (
    current?.status === 'pending' ||
    previous?.status === 'pending'
  );

  const uncertain = (
    current?.status === 'uncertain' ||
    previous?.status === 'uncertain'
  );

  const recoveryDate = (
    current?.status === 'uncertain'
      ? today
      : unresolvedPrevious
        ? previousDate
        : null
  );

  const noteLength = Array.from(note).length;

  const noteValid = (
    noteLength <= 1000 &&
    !note.includes('\0')
  );

  const eligible = (
    canConfirmCollection(bin, role) &&
    isCollectionActor(userId) &&
    Boolean(today)
  );

  function openForm() {
    if (
      disabled ||
      !eligible ||
      requestLock.current ||
      confirmedToday ||
      duplicateToday ||
      pending ||
      uncertain
    ) {
      return;
    }

    setNote('');
    setAgreed(false);
    setError('');
    setRecoveryMessage('');
    setManualRecoveryOpen(false);
    setOpen(true);
  }

  function cancelForm() {
    if (requestLock.current) return;

    setOpen(false);
    setNote('');
    setAgreed(false);
    setError('');
  }

  async function handleSubmit(event) {
    event.preventDefault();

    if (
      requestLock.current ||
      disabled ||
      !eligible ||
      !agreed ||
      !noteValid ||
      confirmedToday ||
      duplicateToday ||
      pending ||
      uncertain
    ) {
      return;
    }

    const requestDate = getCollectionDate();

    if (requestDate !== today) {
      setError(
        'Tanggal pengangkutan telah berubah. Tunggu pembaruan halaman monitoring.'
      );
      setAgreed(false);
      return;
    }

    const actor = userId.toLowerCase();

    const previousState = readCollectionState(
      actor,
      binId,
      previousDate
    );

    if (
      previousState?.status === 'pending' ||
      previousState?.status === 'uncertain'
    ) {
      setError(
        'Periksa terlebih dahulu status pengangkutan sebelumnya.'
      );
      return;
    }

    if (
      !beginCollectionSubmission(
        actor,
        binId,
        requestDate
      )
    ) {
      setError(
        'Status konfirmasi telah berubah. Periksa informasi terbaru.'
      );
      return;
    }

    requestLock.current = true;
    setLoading(true);
    setError('');
    setRecoveryMessage('');
    setManualRecoveryOpen(false);

    function markUncertain() {
      writeCollectionState(
        actor,
        binId,
        requestDate,
        {
          status: 'uncertain',
          date: requestDate,
        }
      );

      const settledDate = getCollectionDate();

      // A request crossing midnight may have been
      // processed by the server on the following day.
      if (
        settledDate &&
        settledDate !== requestDate &&
        !readCollectionState(
          actor,
          binId,
          settledDate
        )
      ) {
        writeCollectionState(
          actor,
          binId,
          settledDate,
          {
            status: 'uncertain',
            date: settledDate,
          }
        );
      }
    }

    try {
      const result = await confirmCollection(
        binId,
        note,
        actor,
        requestDate
      );

      const record = result.confirmation;
      const serverDate = record.tanggal_pengangkutan;

      const saved = writeCollectionState(
        actor,
        binId,
        serverDate,
        {
          status: 'confirmed',
          date: serverDate,
          confirmedAt: record.waktu_konfirmasi,
        }
      );

      if (!saved) {
        markUncertain();

        setError(
          'Respons diterima, tetapi status pengangkutan belum dapat diverifikasi.'
        );
      } else if (serverDate !== requestDate) {
        clearCollectionState(
          actor,
          binId,
          requestDate
        );
      }

      setOpen(false);
      setNote('');
      setAgreed(false);

    } catch (requestError) {
      setAgreed(false);

      setError(
        requestError?.message ||
        'Konfirmasi belum dapat diproses.'
      );

      if (
        requestError?.status === 409 &&
        requestError?.code === 'collection_date_changed'
      ) {
        clearCollectionState(
          actor,
          binId,
          requestDate
        );

        setAgreed(false);
        setOpen(false);
        setNote('');

        setError(
          'Tanggal pengangkutan telah berubah. Silakan muat ulang halaman dan lakukan konfirmasi kembali.'
        );

      } else if (
        requestError?.code ===
        'collection_already_confirmed'
      ) {
        if (getCollectionDate() === requestDate) {
          writeCollectionState(
            actor,
            binId,
            requestDate,
            {
              status: 'duplicate',
              date: requestDate,
            }
          );
        } else {
          markUncertain();
        }

        setOpen(false);

      } else if (
        !requestError?.status ||
        requestError.status === 408 ||
        requestError.status >= 500
      ) {
        markUncertain();
        setOpen(false);

      } else {
        clearCollectionState(
          actor,
          binId,
          requestDate
        );

        if (
          requestError.status === 401 ||
          requestError.status === 403 ||
          requestError.status === 404 ||
          requestError.status === 409
        ) {
          setOpen(false);
        }
      }

    } finally {
      requestLock.current = false;
      setLoading(false);
    }
  }

  async function handleRecovery() {
    if (
      disabled ||
      !eligible ||
      pending ||
      !uncertain ||
      !recoveryDate ||
      requestLock.current
    ) {
      return;
    }

    const actor = userId.toLowerCase();
    const date = recoveryDate;

    requestLock.current = true;
    setChecking(true);
    setRecoveryMessage('');

    try {
      let matched = null;

      // Bounded read-only history lookup.
      // An absent result is never proof of failure.
      for (let page = 0; page < 10; page++) {
        const result = await getCollectionHistory(
          100,
          page * 100,
          undefined,
          actor
        );

        if (result.role !== 'petugas') {
          throw new Error(
            'Hak akses riwayat tidak sesuai.'
          );
        }

        matched = result.results.find(item =>
          item.id_tong === binId &&
          item.tanggal_pengangkutan === date &&
          typeof item.id_petugas === 'string' &&
          item.id_petugas.toLowerCase() === actor
        );

        if (matched || !result.has_more) {
          break;
        }
      }

      if (matched) {
        const saved = writeCollectionState(
          actor,
          binId,
          date,
          {
            status: 'confirmed',
            date,
            confirmedAt: matched.waktu_konfirmasi,
          }
        );

        if (!saved) {
          throw new Error(
            'Data riwayat belum dapat diverifikasi.'
          );
        }

        setError('');
        setRecoveryMessage(
          'Konfirmasi ditemukan dalam riwayat Anda.'
        );

      } else {
        setRecoveryMessage(
          'Konfirmasi belum ditemukan. Status pengangkutan masih belum pasti. Periksa kondisi pengangkutan bersama petugas terkait.'
        );
      }

    } catch (recoveryError) {
      setRecoveryMessage(
        recoveryError?.message ||
        'Riwayat belum dapat diperiksa.'
      );

    } finally {
      requestLock.current = false;
      setChecking(false);
    }
  }

  function handleManualRecovery() {
    if (
      disabled ||
      !eligible ||
      pending ||
      !uncertain ||
      !recoveryDate ||
      requestLock.current
    ) {
      return;
    }

    setManualRecoveryOpen(false);

    const record = readCollectionState(
      userId,
      binId,
      recoveryDate
    );

    if (record?.status !== 'uncertain') {
      return;
    }

    clearCollectionState(
      userId,
      binId,
      recoveryDate
    );

    setError('');
    setNote('');
    setAgreed(false);
    setOpen(false);
    setRecoveryMessage(
      'Silakan buka kembali formulir jika tidak ada status lain yang belum pasti.'
    );
  }

  if (!eligible) return null;

  return (
    <section
      className="sb-collection"
      aria-label="Konfirmasi pengangkutan"
    >
      {confirmedToday && (
        <div
          className="sb-collection-feedback success"
          role="status"
        >
          <strong>
            Pengangkutan berhasil dikonfirmasi
          </strong>

          <small>
            {formatConfirmationTime(
              confirmation.waktu_konfirmasi
            )}
          </small>
        </div>
      )}

      {duplicateToday && (
        <div
          className="sb-collection-feedback info"
          role="status"
        >
          Pengangkutan tong ini sudah
          dikonfirmasi hari ini.
        </div>
      )}

      {error && !duplicateToday && (
        <div
          className="sb-collection-feedback error"
          role="alert"
        >
          {error}
        </div>
      )}

      {pending && (
        <p
          className="sb-collection-notice"
          role="status"
        >
          Konfirmasi sedang diproses.
          Jangan mengirimkan konfirmasi kembali.
        </p>
      )}

      {uncertain && (
        <>
          <p
            className="sb-collection-notice"
            role="status"
          >
            Status pengangkutan belum pasti.
            Periksa riwayat sebelum mengirim
            konfirmasi kembali.
          </p>

          <button
            type="button"
            className="sb-collection-trigger"
            disabled={checking || pending || disabled}
            onClick={handleRecovery}
          >
            {checking
              ? 'Memeriksa riwayat...'
              : 'Periksa Riwayat Pengangkutan'}
          </button>

          <button
            type="button"
            className="sb-collection-trigger"
            disabled={checking || pending || disabled}
            aria-expanded={manualRecoveryOpen}
            aria-controls={`${formId}-recovery`}
            onClick={() => setManualRecoveryOpen(true)}
          >
            Buka Kembali Formulir
          </button>

          {manualRecoveryOpen && (
            <div
              id={`${formId}-recovery`}
              className="sb-collection-recovery"
              role="group"
              aria-labelledby={`${formId}-recovery-title`}
            >
              <h3 id={`${formId}-recovery-title`}>
                Buka kembali formulir?
              </h3>

              <p>
                Pastikan riwayat dan kondisi pengangkutan
                sudah diperiksa. Membuka formulir tidak
                membatalkan konfirmasi sebelumnya.
              </p>

              <div className="sb-collection-actions">
                <button
                  type="button"
                  className="sb-collection-cancel"
                  onClick={() => setManualRecoveryOpen(false)}
                >
                  Batal
                </button>

                <button
                  type="button"
                  className="sb-collection-submit"
                  disabled={disabled || pending || checking}
                  onClick={handleManualRecovery}
                >
                  Lanjutkan
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {recoveryMessage && (
        <p
          className="sb-collection-notice"
          role="status"
        >
          {recoveryMessage}
        </p>
      )}

      {!open &&
        !confirmedToday &&
        !duplicateToday &&
        !pending &&
        !uncertain && (
          <button
            type="button"
            className="sb-collection-trigger"
            disabled={disabled || loading}
            aria-expanded={false}
            onClick={openForm}
          >
            Konfirmasi Pengangkutan
          </button>
        )}

      {open &&
        !confirmedToday &&
        !duplicateToday &&
        !uncertain &&
        (!pending || loading) && (
        <form
          id={formId}
          className="sb-collection-form"
          onSubmit={handleSubmit}
          aria-labelledby={`${formId}-title`}
          aria-busy={loading}
        >
          <header className="sb-collection-heading">
            <h3 id={`${formId}-title`}>
              Konfirmasi Pengangkutan
            </h3>

            <p>
              Catat pengangkutan sampah yang
              telah dilakukan.
            </p>
          </header>

          <dl className="sb-collection-details">
            <div>
              <dt>Kode tong</dt>
              <dd>{bin.kode_tong}</dd>
            </div>

            <div>
              <dt>Lokasi</dt>
              <dd>
                {bin.lokasi?.nama_lokasi ||
                  'Lokasi belum tersedia'}
              </dd>
            </div>

            <div>
              <dt>Kepenuhan terakhir</dt>
              <dd>
                {formatFullness(
                  bin.monitoring?.tingkat_kepenuhan
                )}
              </dd>
            </div>

            <div>
              <dt>Jenis tong</dt>
              <dd>Fisik aktif</dd>
            </div>
          </dl>

          <div className="sb-collection-field">
            <label htmlFor={`${formId}-note`}>
              Catatan pengangkutan
              <span> (opsional)</span>
            </label>

            <textarea
              id={`${formId}-note`}
              value={note}
              rows={3}
              disabled={loading || disabled}
              placeholder="Tambahkan catatan jika diperlukan..."
              aria-describedby={`${formId}-counter`}
              aria-invalid={!noteValid}
              onChange={(event) => {
                setNote(event.target.value);
              }}
            />

            <small
              id={`${formId}-counter`}
              className="sb-collection-counter"
            >
              {noteLength}/1000 karakter
            </small>

            {!noteValid && (
              <small
                className="sb-collection-validation"
                role="alert"
              >
                Catatan tidak valid atau
                melebihi 1000 karakter.
              </small>
            )}
          </div>

          <label className="sb-collection-agreement">
            <input
              type="checkbox"
              checked={agreed}
              disabled={loading || disabled}
              onChange={(event) => {
                setAgreed(event.target.checked);
              }}
            />

            <span>
              Saya memastikan pengangkutan sampah
              pada tong ini telah dilakukan.
            </span>
          </label>

          <p className="sb-collection-notice">
            Konfirmasi mencatat aktivitas pengangkutan.
            Data kepenuhan tetap mengikuti pembacaan
            sensor terakhir.
          </p>

          <div className="sb-collection-actions">
            <button
              type="button"
              className="sb-collection-cancel"
              disabled={loading}
              onClick={cancelForm}
            >
              Batal
            </button>

            <button
              type="submit"
              className="sb-collection-submit"
              disabled={
                loading ||
                disabled ||
                !agreed ||
                !noteValid ||
                !eligible ||
                pending ||
                uncertain
              }
            >
              {loading
                ? 'Memproses...'
                : 'Ya, Konfirmasi'}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}


export default function CollectionConfirmation(props) {
  if (
    !canConfirmCollection(props.bin, props.role) ||
    !isCollectionActor(props.userId)
  ) {
    return null;
  }

  const nowMs = props.nowMs;

  if (!Number.isFinite(nowMs)) return null;

  const date = getCollectionDate(nowMs);

  const key = getCollectionStateKey(
    props.userId,
    props.bin.id_tong,
    date
  );

  if (!key) return null;

  return (
    <CollectionConfirmationForm
      key={key}
      {...props}
      nowMs={nowMs}
    />
  );
}
