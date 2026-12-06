import {
  safeFetch,
  safeJson,
  getAppMessage,
} from './appMessages';

export async function getDailyPublicClustering({ signal } = {}) {

  const response = await safeFetch(
    '/api/clustering/daily-public/',
    {
      method: 'GET',
      headers: {
        Accept: 'application/json',
      },
      cache: 'no-store',
      signal,
    }
  );

  const payload = await safeJson(
    response,
    'publicClustering'
  );

  if (!response.ok) {
    throw new Error(
      getAppMessage(
        response.status,
        'publicClustering'
      )
    );
  }

  if (
    payload?.mode !== 'ringkasan_pengujian_harian' ||
    payload?.operasional_tervalidasi !== false ||
    typeof payload?.tersedia !== 'boolean' ||
    !Array.isArray(payload?.kelompok) ||
    payload.kelompok.length !== 3 ||
    !Array.isArray(payload?.belum_terkelompok)
  ) {
    throw new Error(
      getAppMessage(503, 'publicClustering')
    );
  }

  const expected = [
    'Keterisian rendah',
    'Keterisian menengah',
    'Keterisian tinggi',
  ];

  const ids = new Set();

  for (const group of payload.kelompok) {

    if (
      !Number.isInteger(group.cluster_id) ||
      expected[group.cluster_id] !== group.profil_cluster ||
      ids.has(group.cluster_id) ||
      !Array.isArray(group.lokasi) ||
      group.jumlah_tong !== group.lokasi.length ||
      (
        payload.tersedia &&
        (
          !Number.isFinite(group.persentase) ||
          group.persentase < 0 ||
          group.persentase > 100
        )
      )
    ) {
      throw new Error(
        getAppMessage(503, 'publicClustering')
      );
    }

    ids.add(group.cluster_id);
  }

  return payload;
}
