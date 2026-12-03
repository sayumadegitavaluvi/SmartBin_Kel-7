import { getAppMessage, safeFetch, getAuthMessage, safeJson } from './appMessages.js';

const PUBLIC_CLUSTERING_ENDPOINT =
  '/api/clustering/public-overview/';

export async function getPublicClusteringOverview(options = {}) {
  const response = await safeFetch(PUBLIC_CLUSTERING_ENDPOINT, {
    method: 'GET',
    headers: {
      Accept: 'application/json',
    },
    credentials: 'omit',
    signal: options.signal,
  });

  if (!response.ok) {
    throw new Error(
      getAppMessage(response.status, 'publicClustering')
    );
  }

  const data = await safeJson(response, 'publicClustering');

  if (
    data?.mode !== 'ringkasan_publik' ||
    !Array.isArray(data.results) ||
    typeof data.jumlah_tong !== 'number'
  ) {
    throw new Error(
      'Data belum dapat ditampilkan. Silakan coba kembali nanti.'
    );
  }

  return data;
}
