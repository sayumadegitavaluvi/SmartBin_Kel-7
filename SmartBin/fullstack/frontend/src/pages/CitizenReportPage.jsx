import SmartBinSelect from '../components/SmartBinSelect';
import { useEffect, useRef, useState } from 'react';
import './CitizenReportPage.css';
import {
  submitCitizenReport,
  trackCitizenReport,
} from '../services/citizenReportService';

const kategoriLaporan = [
  { value: 'sampah_penuh', label: 'Sampah penuh', role: 'Petugas' },
  { value: 'belum_diangkut', label: 'Sampah belum diangkut', role: 'Petugas' },
  { value: 'berserakan', label: 'Sampah berserakan', role: 'Petugas' },
  { value: 'sensor_rusak', label: 'Sensor atau perangkat IoT rusak', role: 'Pengelola' },
  { value: 'tong_rusak', label: 'Tong sampah rusak atau pecah', role: 'Pengelola' },
  { value: 'masalah_aplikasi', label: 'Masalah data atau aplikasi SmartBin', role: 'Admin' },
  { value: 'lainnya', label: 'Laporan lainnya', role: 'Admin' },
];

function CitizenReportPage({ bins = [] }) {
  const [nama, setNama] = useState('');
  const [tong, setTong] = useState('');
  const [kategori, setKategori] = useState('');
  const [deskripsi, setDeskripsi] = useState('');
  const [foto, setFoto] = useState(null);
  const photoPreviewRef = useRef(null);
  const [kameraAktif, setKameraAktif] = useState(false);
  const [kameraError, setKameraError] = useState('');
  const [fotoError, setFotoError] = useState('');
  const [sending, setSending] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [submittedReport, setSubmittedReport] = useState(null);

  const [trackingCode, setTrackingCode] = useState('');
  const [trackingResult, setTrackingResult] = useState(null);
  const [trackingError, setTrackingError] = useState('');
  const [trackingBusy, setTrackingBusy] = useState(false);
  const [copyMessage, setCopyMessage] = useState('');

  const submittingRef = useRef(false);

  const videoRef = useRef(null);
  const streamRef = useRef(null);

  function tutupKamera() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setKameraAktif(false);
  }

  async function bukaKamera() {
    setFotoError('');
    setKameraError('');

    if (!navigator.mediaDevices?.getUserMedia) {
      setKameraError('Browser tidak mendukung akses kamera langsung.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
        audio: false,
      });

      streamRef.current = stream;
      setKameraAktif(true);
    } catch {
      setKameraError(
        'Kamera gagal dibuka. Periksa izin kamera browser dan perangkat.'
      );
    }
  }

  useEffect(() => {
    if (kameraAktif && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
      videoRef.current.play().catch(() => {
        setKameraError('Pratinjau kamera tidak dapat diputar.');
      });
    }
  }, [kameraAktif]);

  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  function jepretFoto() {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) {
      setKameraError('Kamera belum siap. Coba beberapa saat lagi.');
      return;
    }

    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0);

    canvas.toBlob((blob) => {
      if (!blob) {
        setKameraError('Gagal mengambil foto.');
        return;
      }

      const file = new File(
        [blob],
        'smartbin-foto-' + Date.now() + '.jpg',
        { type: 'image/jpeg' }
      );
      setFoto(file);
      tutupKamera();
    }, 'image/jpeg', 0.85);
  }


  const pilihanKategori = kategoriLaporan.find(
    (item) => item.value === kategori
  );

  useEffect(() => {
    const image = photoPreviewRef.current;

    if (!foto || !image) return;

    const url = URL.createObjectURL(foto);

    image.src = url;

    return () => {
      image.removeAttribute('src');
      URL.revokeObjectURL(url);
    };
  }, [foto]);

  function handleFoto(event) {
    const file = event.target.files?.[0];

    if (!file) return;
    setFotoError('');

    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setFotoError('Format foto tidak didukung. Gunakan foto JPG, PNG, atau WebP.');
      event.target.value = '';
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setFotoError('Ukuran foto melebihi 5 MB. Silakan pilih foto yang lebih kecil.');
      event.target.value = '';
      return;
    }

    setFoto(file);
  }

  function hapusFoto() {
    setFotoError('');
    setFoto(null);
    const inputs = document.querySelectorAll(
      '.citizen-report input[type="file"]'
    );
    inputs.forEach((input) => { input.value = ''; });
  }


  async function handleSubmit(event) {
    event.preventDefault();

    if (submittingRef.current) return;

    setSubmitError('');
    setSubmittedReport(null);
    setCopyMessage('');

    const binId = Number(tong);

    if (!Number.isSafeInteger(binId) || binId <= 0) {
      setSubmitError('Silakan pilih tempat sampah.');
      return;
    }

    if (!kategoriLaporan.some(item => item.value === kategori)) {
      setSubmitError('Silakan pilih jenis masalah.');
      return;
    }

    if (deskripsi.trim().length < 10 ||
        deskripsi.trim().length > 1000) {
      setSubmitError('Deskripsi harus terdiri dari 10–1000 karakter.');
      return;
    }

    submittingRef.current = true;
    setSending(true);

    try {
      const report = await submitCitizenReport({
        id_tong: binId,
        nama_pelapor: nama.trim() || null,
        kategori,
        deskripsi: deskripsi.trim(),
      }, foto);

      setSubmittedReport(report);
      setTrackingCode(report.kode_pelacakan);
      setTrackingResult(report);
      setTrackingError('');

      setNama('');
      setTong('');
      setKategori('');
      setDeskripsi('');
      hapusFoto();
      tutupKamera();

    } catch (error) {
      setSubmitError(error.message);
    } finally {
      submittingRef.current = false;
      setSending(false);
    }
  }

  async function handleTracking(event) {
    event.preventDefault();

    if (trackingBusy) return;

    setTrackingError('');
    setTrackingResult(null);

    const code = trackingCode.trim().toLowerCase();

    const uuidPattern =
      /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

    if (!uuidPattern.test(code)) {
      setTrackingError('Masukkan kode pelacakan yang valid.');
      return;
    }

    setTrackingBusy(true);

    try {
      const report = await trackCitizenReport(code);
      setTrackingResult(report);
    } catch (error) {
      setTrackingError(error.message);
    } finally {
      setTrackingBusy(false);
    }
  }

  async function copyTrackingCode() {
    try {
      await navigator.clipboard.writeText(
        submittedReport.kode_pelacakan
      );

      setCopyMessage('Kode berhasil disalin.');
    } catch {
      setCopyMessage('Silakan salin kode secara manual.');
    }
  }

  const statusLabels = {
    menunggu: 'Menunggu Penanganan',
    perlu_tinjauan: 'Perlu Tinjauan Admin',
    diproses: 'Sedang Diproses',
    selesai: 'Selesai',
    ditolak: 'Ditolak',
  };

  return (
    <section className="citizen-report">
      <header>
        <p className="citizen-report-eyebrow">SMARTBIN | LAPORAN WARGA</p>
        <h1>Laporkan Masalah Tempat Sampah</h1>
        <p>
          Bantu menjaga kebersihan lingkungan dengan melaporkan
          masalah tempat sampah, pengangkutan, atau perangkat SmartBin.
        </p>
      </header>

      <form
        className="citizen-report-form"
        onSubmit={handleSubmit}
      >
        <h2>Informasi Laporan</h2>
        <p className="cr-form-description">
          Lengkapi informasi berikut. Laporan dapat dibuat tanpa login.
        </p>

        <label htmlFor="cr-nama">Nama pelapor (opsional)</label>
        <input
          id="cr-nama"
          value={nama}
          onChange={(event) => setNama(event.target.value)}
          placeholder="Masukkan nama Anda"
          maxLength={100}
        />

        <label htmlFor="cr-tong">Tempat sampah</label>
        <SmartBinSelect
            id="cr-tong"
            value={tong}
            onChange={setTong}
            placeholder="Pilih tempat sampah"
            options={bins.map((bin) => ({
              value: String(bin.id_tong),
              label: `${bin.kode_tong} - ${bin.lokasi?.nama_lokasi || 'Lokasi belum tersedia'}`,
            }))}
          />

        <label htmlFor="cr-kategori">Jenis masalah</label>
        <SmartBinSelect
            id="cr-kategori"
            value={kategori}
            onChange={setKategori}
            placeholder="Pilih jenis masalah"
            options={kategoriLaporan.map((item) => ({
              value: item.value,
              label: item.label,
            }))}
          />

        {pilihanKategori && (
          <div className="cr-role-info" role="status">
            <strong>Tujuan laporan: {pilihanKategori.role}</strong>
            <span>
              Laporan kategori ini akan diteruskan atau ditinjau oleh
              tim {pilihanKategori.role}.
            </span>
          </div>
        )}

        <label htmlFor="cr-deskripsi">Deskripsi masalah</label>
        <textarea
          id="cr-deskripsi"
          value={deskripsi}
          onChange={(event) => setDeskripsi(event.target.value)}
          placeholder="Jelaskan kondisi yang ingin dilaporkan..."
          rows={5}
          maxLength={1000}
        />

        <div className="cr-photo-section">
          <h3>Lampiran Foto (Opsional)</h3>
          <p>
            Sertakan foto kondisi di lapangan. Maksimal 5 MB,
            format JPG, PNG, atau WebP.
          </p>

          <div className="cr-photo-actions">
            <button
              type="button"
              className="cr-camera-trigger"
              onClick={bukaKamera}
            >
              Ambil Foto
            </button>

            <label className="cr-photo-button cr-photo-secondary" htmlFor="cr-galeri">
              Pilih dari Galeri
            </label>
            <input
              id="cr-galeri"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={handleFoto}
            />
          </div>

          {fotoError && (
            <p className="cr-camera-error" role="alert">
              {fotoError}
            </p>
          )}

          {kameraError && (
            <p className="cr-camera-error" role="alert">{kameraError}</p>
          )}

          {kameraAktif && (
            <div className="cr-camera-panel">
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                aria-label="Pratinjau kamera"
              />
              <div className="cr-camera-controls">
                <button type="button" onClick={jepretFoto}>
                  Jepret Foto
                </button>
                <button type="button" onClick={tutupKamera}>
                  Tutup Kamera
                </button>
              </div>
            </div>
          )}

          {foto && (
            <div className="cr-photo-preview">
              <img
              ref={photoPreviewRef}
              alt="Pratinjau lampiran laporan warga"
            />
              <div>
                <span>{foto.name}</span>
                <button type="button" onClick={hapusFoto}>
                  Hapus Foto
                </button>
              </div>
            </div>
          )}
        </div>


        {submitError && (
          <p className="cr-submit-error" role="alert">
            {submitError}
          </p>
        )}

        <p className="cr-development-note">
          Foto bersifat opsional dan akan dikompresi
          secara otomatis sebelum dikirim.
        </p>

        <button
          type="submit"
          className="cr-submit-button"
          disabled={sending}
        >
          {sending ? 'Mengirim laporan...' : 'Kirim Laporan'}
        </button>

      </form>

      {submittedReport && (
        <section className="cr-success-card" role="status">
          <h2>Laporan Berhasil Dikirim</h2>

          <p>
            Terima kasih telah membantu menjaga kebersihan lingkungan.
            Simpan kode berikut untuk melacak laporan Anda.
          </p>

          <code className="cr-tracking-code">
            {submittedReport.kode_pelacakan}
          </code>

          <button
            type="button"
            className="cr-copy-button"
            onClick={copyTrackingCode}
          >
            Salin Kode Pelacakan
          </button>

          {copyMessage && <p>{copyMessage}</p>}
        </section>
      )}

      <form
        className="citizen-report-form cr-tracking-form"
        onSubmit={handleTracking}
      >
        <h2>Lacak Status Laporan</h2>

        <p className="cr-form-description">
          Masukkan kode pelacakan untuk mengetahui perkembangan laporan.
        </p>

        <label htmlFor="cr-tracking-code">
          Kode Pelacakan
        </label>

        <input
          id="cr-tracking-code"
          value={trackingCode}
          onChange={event => {
            setTrackingCode(event.target.value);
            setTrackingResult(null);
          }}
          placeholder="Masukkan kode pelacakan"
          autoComplete="off"
          spellCheck={false}
          maxLength={36}
        />

        <button
          type="submit"
          className="cr-submit-button"
          disabled={trackingBusy}
        >
          {trackingBusy ? 'Mencari laporan...' : 'Lacak Laporan'}
        </button>

        {trackingError && (
          <p className="cr-submit-error" role="alert">
            {trackingError}
          </p>
        )}

        {trackingResult && (
          <div className="cr-tracking-result" role="status">
            <span
              className={
                'cr-status-badge cr-status-' + trackingResult.status
              }
            >
              {statusLabels[trackingResult.status] ||
                trackingResult.status}
            </span>

            <dl>
              <dt>Jenis masalah</dt>
              <dd>
                {kategoriLaporan.find(
                  item => item.value === trackingResult.kategori
                )?.label || trackingResult.kategori}
              </dd>

              <dt>Waktu laporan</dt>
              <dd>
                {new Date(
                  trackingResult.created_at
                ).toLocaleString('id-ID')}
              </dd>

              <dt>Pembaruan terakhir</dt>
              <dd>
                {new Date(
                  trackingResult.updated_at ||
                  trackingResult.created_at
                ).toLocaleString('id-ID')}
              </dd>
            </dl>
          </div>
        )}
      </form>
    </section>
  );
}

export default CitizenReportPage;
