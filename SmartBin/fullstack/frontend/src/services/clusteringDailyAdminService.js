import { supabase } from '../lib/supabase';

import {
  safeFetch,
  safeJson,
  getAppMessage,
} from './appMessages';


const BASE_URL = '/api/clustering';

const PERSISTENT_SOURCES = new Set([
  'fisik',
  'simulasi',
  'gabungan',
]);


export class DailyClusteringAdminError extends Error {

  constructor(message, status = 0, payload = null) {

    super(message);

    this.name = 'DailyClusteringAdminError';
    this.status = status;
    this.payload = payload;

  }

}


async function adminRequest(
  endpoint,
  { method = 'GET', body, signal } = {}
) {

  const { data, error } =
    await supabase.auth.getSession();

  const token = data?.session?.access_token;

  if (error || !token) {

    throw new DailyClusteringAdminError(
      'Sesi Admin tidak tersedia. Silakan masuk kembali.',
      401,
    );

  }

  const headers = {
    Accept: 'application/json',
    Authorization: `Bearer ${token}`,
  };

  if (body !== undefined) {

    headers['Content-Type'] = 'application/json';

  }

  const response = await safeFetch(
    `${BASE_URL}${endpoint}`,
    {
      method,
      headers,
      credentials: 'same-origin',
      cache: 'no-store',
      signal,
      ...(body !== undefined
        ? { body: JSON.stringify(body) }
        : {}),
    },
  );

  const payload = await safeJson(
    response,
    'clustering',
  );

  if (!response.ok) {

    let message = getAppMessage(
      response.status,
      'clustering',
      payload?.detail,
    );

    if (
      response.status === 409 &&
      payload?.status_publikasi === 'publikasi_pengujian'
    ) {

      message =
        'Hasil analisis sudah dipublikasikan dan tidak dapat diubah.';

    }

    if (
      response.status === 409 &&
      payload?.code === 'snapshot_revision_conflict'
    ) {
      message =
        'Hasil analisis telah berubah. Perbarui detail sebelum publikasi.';
    }

    throw new DailyClusteringAdminError(
      message,
      response.status,
      payload,
    );

  }

  if (
    payload?.mode !== 'pengujian' ||
    payload?.operasional_tervalidasi !== false
  ) {

    throw new DailyClusteringAdminError(
      'Respons pengelolaan AI tidak sesuai.',
    );

  }

  return payload;

}


export async function previewDailyClustering(
  tanggal,
  sumber,
  { signal } = {},
) {

  const params = new URLSearchParams({
    tanggal,
    sumber,
  });

  const payload = await adminRequest(
    `/daily-preview/?${params.toString()}`,
    { signal },
  );

  if (
    payload.tanggal !== tanggal ||
    payload.sumber !== sumber ||
    !Array.isArray(payload.hasil) ||
    !Number.isInteger(payload.jumlah_pembacaan) ||
    !Number.isInteger(payload.jumlah_cluster_berhasil)
  ) {

    throw new DailyClusteringAdminError(
      'Data preview AI tidak sesuai.',
    );

  }

  return payload;

}


export async function saveDailyClustering(
  tanggal,
  sumber,
  { signal } = {},
) {

  if (!PERSISTENT_SOURCES.has(sumber)) {

    throw new DailyClusteringAdminError(
      'Hasil simulasi pengujian tidak dapat disimpan.',
      400,
    );

  }

  const payload = await adminRequest(
    '/daily-save/',
    {
      method: 'POST',
      body: { tanggal, sumber },
      signal,
    },
  );

  if (
    !Number.isSafeInteger(payload.id_run) ||
    payload.id_run <= 0 ||
    payload.tanggal !== tanggal ||
    payload.sumber !== sumber ||
    payload.status_publikasi !== 'draft' ||
    !Number.isInteger(payload.jumlah_hasil) ||
    !Number.isInteger(payload.jumlah_terkelompok)
  ) {

    throw new DailyClusteringAdminError(
      'Respons penyimpanan AI tidak sesuai. Periksa status snapshot sebelum mencoba kembali.',
    );

  }

  return payload;

}


export async function publishDailyClustering(
  idRun,
  revision,
  { signal } = {},
) {

  if (
    !Number.isSafeInteger(idRun) ||
    idRun <= 0
  ) {

    throw new DailyClusteringAdminError(
      'Hasil analisis tidak valid.',
      400,
    );

  }

  if (
    typeof revision !== 'string' ||
    !/^[a-f0-9]{64}$/.test(revision)
  ) {
    throw new DailyClusteringAdminError(
      'Periksa snapshot terlebih dahulu sebelum publikasi.',
      400,
    );
  }

  const payload = await adminRequest(
    '/daily-publish/',
    {
      method: 'POST',
      body: { id_run: idRun, revision },
      signal,
    },
  );

  if (
    payload.id_run !== idRun ||
    payload.status_publikasi !== 'publikasi_pengujian' ||
    typeof payload.already_published !== 'boolean' ||
    !payload.waktu_publikasi
  ) {

    throw new DailyClusteringAdminError(
      'Respons publikasi AI tidak sesuai. Periksa status snapshot sebelum mencoba kembali.',
    );

  }

  return payload;

}


export async function getDailySnapshot(
  idRun,
  { signal } = {},
) {

  if (!Number.isSafeInteger(idRun) || idRun <= 0) {

    throw new DailyClusteringAdminError(
      'Hasil analisis tidak valid.',
      400,
    );

  }

  const payload = await adminRequest(
    `/daily-snapshot/${idRun}/`,
    { signal },
  );

  if (
    payload.id_run !== idRun ||
    typeof payload.revision !== 'string' ||
    !/^[a-f0-9]{64}$/.test(payload.revision) ||
    !Array.isArray(payload.hasil) ||
    !Number.isInteger(payload.jumlah_tong) ||
    !Number.isInteger(payload.jumlah_terkelompok) ||
    !Number.isInteger(payload.jumlah_belum_terkelompok) ||
    payload.jumlah_tong !== payload.hasil.length ||
    payload.jumlah_tong !==
      payload.jumlah_terkelompok +
      payload.jumlah_belum_terkelompok ||
    !['draft', 'publikasi_pengujian'].includes(
      payload.status_publikasi
    )
  ) {

    throw new DailyClusteringAdminError(
      'Detail hasil analisis belum dapat ditampilkan.',
    );

  }

  return payload;

}


export async function getDailyAnalysisHistory(
  {
    tanggal = '',
    sumber = '',
    status = '',
    limit = 10,
    offset = 0,
  } = {},
  { signal } = {},
) {

  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });

  if (tanggal) params.set('tanggal', tanggal);
  if (sumber) params.set('sumber', sumber);
  if (status) params.set('status', status);

  const payload = await adminRequest(
    `/daily-history/?${params.toString()}`,
    { signal },
  );

  if (
    !Array.isArray(payload.hasil) ||
    !Number.isSafeInteger(payload.total) ||
    payload.total < 0 ||
    payload.limit !== limit ||
    payload.offset !== offset ||
    typeof payload.has_more !== 'boolean' ||
    payload.hasil.length > limit ||
    !payload.hasil.every((item) =>
      Number.isSafeInteger(item.id_run) &&
      item.id_run > 0 &&
      typeof item.tanggal === 'string' &&
      PERSISTENT_SOURCES.has(item.sumber) &&
      ['draft', 'publikasi_pengujian'].includes(
        item.status_publikasi
      ) &&
      Number.isInteger(item.jumlah_tong) &&
      Number.isInteger(item.jumlah_terkelompok) &&
      Number.isInteger(item.jumlah_belum_terkelompok) &&
      item.jumlah_tong >= 0 &&
      item.jumlah_terkelompok >= 0 &&
      item.jumlah_belum_terkelompok >= 0 &&
      item.jumlah_tong ===
        item.jumlah_terkelompok +
        item.jumlah_belum_terkelompok
    )
  ) {

    throw new DailyClusteringAdminError(
      'Riwayat analisis belum dapat ditampilkan.'
    );

  }

  return payload;

}
