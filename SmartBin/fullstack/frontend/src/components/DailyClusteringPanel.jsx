import { useState } from 'react';
import { supabase } from '../lib/supabase';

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

export default function DailyClusteringPanel() {
  const [tanggal, setTanggal] = useState(todayWIB);
  const [sumber, setSumber] = useState('gabungan');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  async function jalankan() {
    setLoading(true);
    setError('');
    setResult(null);

    try {
      const { data, error: authError } =
        await supabase.auth.getSession();

      if (authError || !data.session?.access_token) {
        throw new Error('Silakan login kembali sebagai Admin.');
      }

      const endpoint =
        `/api/clustering/daily-preview/?tanggal=${encodeURIComponent(tanggal)}&sumber=${encodeURIComponent(sumber)}`;

      const response = await fetch(endpoint, {
        method: 'GET',
        headers: {
          Accept: 'application/json',
          Authorization: `Bearer ${data.session.access_token}`,
        },
        credentials: 'same-origin',
      });

      const payload = await response.json().catch(() => null);

      if (!response.ok) {
        throw new Error(
          payload?.detail || `HTTP ${response.status}`
        );
      }

      if (
        payload?.mode !== 'pengujian' ||
        payload?.operasional_tervalidasi !== false ||
        !Array.isArray(payload?.hasil)
      ) {
        throw new Error('Respons AI harian tidak sesuai.');
      }

      setResult(payload);
    } catch (err) {
      setError(err.message || 'Pengujian gagal.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="ai-result" style={{ marginTop: 24 }}>
      <h3>Pengujian AI Clustering Harian</h3>
      <p>
        Algoritma K-Means harian berdasarkan histori
        sensor fisik dan virtual dari Supabase.
      </p>

      <p>
        <strong>Mode pengujian.</strong> Hasil tidak
        disimpan dan tidak digunakan untuk keputusan
        pengangkutan operasional.
      </p>

      <div style={{
        display: 'flex',
        gap: 12,
        flexWrap: 'wrap',
        alignItems: 'end'
      }}>
        <label>
          Sumber Data
          <select
            value={sumber}
            onChange={(event) => setSumber(event.target.value)}
          >
            <option value="gabungan">Gabungan fisik dan virtual Supabase</option>
            <option value="fisik">Sensor fisik Supabase</option>
            <option value="simulasi">Histori virtual Supabase</option>
            <option value="simulasi_lokal">Simulasi 8 tong virtual (lokal)</option>
          </select>
        </label>
        <label>
          Tanggal Analisis (WIB)
          <input
            type="date"
            value={tanggal}
            max={todayWIB()}
            onChange={(event) => setTanggal(event.target.value)}
          />
        </label>

        <button
          type="button"
          disabled={loading || !tanggal}
          onClick={jalankan}
        >
          {loading ? 'Memproses...' : 'Jalankan AI Harian'}
        </button>
      </div>

      {sumber === 'simulasi_lokal' && (
        <p>
          Data simulasi dibuat otomatis untuk pengujian AI.
          Bukan histori operasional dan tidak disimpan ke Supabase.
        </p>
      )}

      {error && <p role="alert">{error}</p>}

      {result && (
        <div style={{ marginTop: 16 }}>
          <p><strong>Tanggal:</strong> {result.tanggal}</p>
          <p><strong>Status:</strong> {result.status}</p>
          <p>
            <strong>Jumlah Pembacaan:</strong>{' '}
            {result.jumlah_pembacaan}
          </p>
          <p>
            <strong>Cluster Berhasil:</strong>{' '}
            {result.jumlah_cluster_berhasil}
          </p>

          {result.hasil.length === 0 && (
            <p>Belum ada histori pada tanggal ini.</p>
          )}

          {result.hasil.map((item) => (
            <div
              key={item.Container_ID}
              style={{
                borderTop: '1px solid #999',
                paddingTop: 12,
                marginTop: 12
              }}
            >
              <p><strong>Tong:</strong> {item.Container_ID}</p>
              <p>
                <strong>Sumber Data:</strong>{' '}
                {({
                  fisik: 'Sensor fisik',
                  simulasi: 'Virtual Supabase',
                  simulasi_lokal: 'Simulasi lokal',
                })[item.Sumber_Data] || 'Tidak tersedia'}
              </p>
              <p>
                <strong>Status AI:</strong>{' '}
                {item.Status_Clustering}
              </p>
              <p>
                <strong>Durasi Valid:</strong>{' '}
                {item.Total_Durasi_Valid_Jam ?? 0} jam
              </p>
              <p>
                <strong>Interval Valid:</strong>{' '}
                {item.Jumlah_Interval_Valid ?? 0}
              </p>
              <p>
                <strong>Profil:</strong>{' '}
                {item.profil_cluster || 'Belum tersedia'}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
