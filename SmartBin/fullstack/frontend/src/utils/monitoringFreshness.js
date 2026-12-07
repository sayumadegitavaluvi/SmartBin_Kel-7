export const FRESHNESS_LIMIT_MINUTES = 15;

export function formatDataAge(ageMinutes) {

  if (!Number.isFinite(ageMinutes) || ageMinutes < 0) {
    return 'Tidak diketahui';
  }

  const totalMinutes = Math.floor(ageMinutes);

  if (totalMinutes === 0) {
    return 'kurang dari 1 menit';
  }

  const days = Math.floor(totalMinutes / 1440);
  const hours = Math.floor((totalMinutes % 1440) / 60);
  const minutes = totalMinutes % 60;

  if (days > 0) {
    return hours > 0
      ? `${days} hari ${hours} jam`
      : `${days} hari`;
  }

  if (hours > 0) {
    return minutes > 0
      ? `${hours} jam ${minutes} menit`
      : `${hours} jam`;
  }

  return `${minutes} menit`;

}

export function getMonitoringFreshness(bin, now = Date.now()) {
  const monitoring = bin.monitoring;

  if (!monitoring) {
    return {
      type: 'empty',
      label: 'Belum ada data',
      description: 'Belum ada pembacaan monitoring',
    };
  }

  if (
    bin.jenis_tong === 'virtual' ||
    monitoring.sumber_data === 'simulasi'
  ) {
    return {
      type: 'simulation',
      label: 'Simulasi',
      description: 'Data uji, bukan sensor fisik',
    };
  }

  const timestamp = Date.parse(
    monitoring.waktu_pembacaan ?? ''
  );

  const ageMs = now - timestamp;

  if (!Number.isFinite(timestamp) || ageMs < 0) {
    return {
      type: 'unknown',
      label: 'Waktu tidak valid',
      description: 'Periksa waktu pembacaan sensor',
    };
  }

  const ageMinutes = Math.floor(ageMs / 60000);
  const freshnessLimitMs = FRESHNESS_LIMIT_MINUTES * 60000;

  if (ageMs <= freshnessLimitMs) {
    return {
      type: 'fresh',
      label: 'Data terbaru',
      description: `Usia data ${formatDataAge(ageMinutes)}`,
    };
  }

  return {
    type: 'stale',
    label: 'Data tidak terbaru',
    description: `Usia data ${formatDataAge(ageMinutes)}`,
  };
}
