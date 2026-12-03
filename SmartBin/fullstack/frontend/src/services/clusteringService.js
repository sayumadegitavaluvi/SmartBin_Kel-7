import { getAppMessage, safeFetch, getAuthMessage, safeJson } from './appMessages.js';

import { supabase } from '../lib/supabase';

const CLUSTERING_ENDPOINT = '/api/clustering/predict/';

export async function predictClustering(
  records,
  { signal, csrfToken } = {}
) {
  if (
    !Array.isArray(records) ||
    records.length < 1 ||
    records.length > 100
  ) {
    throw new Error('Masukkan 1 sampai 100 data pengujian.');
  }

  const { data, error } = await supabase.auth.getSession();

  if (error) {
    throw new Error('Gagal membaca sesi login.');
  }

  const token = data.session?.access_token;

  if (!token) {
    throw new Error('Sesi login tidak tersedia. Silakan login kembali.');
  }

  const headers = {
    Accept: 'application/json',
    'Content-Type': 'application/json',
    Authorization: `Bearer ${token}`,
  };

  if (csrfToken) {
    headers['X-CSRFToken'] = csrfToken;
  }

  const response = await safeFetch(CLUSTERING_ENDPOINT, {
    method: 'POST',
    headers,
    credentials: 'same-origin',
    signal,
    body: JSON.stringify({
      data: records,
    }),
  });

  const result = await response.json().catch(() => null);

  if (response.status === 401 || response.status === 403) {
    throw new Error(
      'Akses AI memerlukan login yang terautentikasi.'
    );
  }

  if (!response.ok) {
    throw new Error(
      getAppMessage(response.status, 'clustering', result?.detail)
    );
  }

  if (
    result?.mode !== 'pengujian' ||
    result?.operasional_tervalidasi !== false ||
    !Array.isArray(result?.results)
  ) {
    throw new Error('Hasil analisis belum dapat ditampilkan. Silakan coba kembali.');
  }

  return result;
}
