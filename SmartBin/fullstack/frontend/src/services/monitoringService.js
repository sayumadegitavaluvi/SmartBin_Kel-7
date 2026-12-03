import { getAppMessage, safeFetch, getAuthMessage, safeJson } from './appMessages.js';

export async function getLatestBinMonitoring(binIdentifier, signal) {
  const response = await safeFetch(
    `/api/bins/${encodeURIComponent(binIdentifier)}/latest/`,
    {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal,
      cache: 'no-store',
    }
  );

  if (!response.ok) {
    throw new Error(
      getAppMessage(response.status, 'monitoring')
    );
  }

  return safeJson(response, 'monitoring');
}

export async function getAllLatestBinsMonitoring(signal) {
  const response = await safeFetch('/api/bins/latest/', {
    method: 'GET',
    headers: { Accept: 'application/json' },
    signal,
    cache: 'no-store',
  });

  if (!response.ok) {
    throw new Error(
      getAppMessage(response.status, 'monitoring')
    );
  }

  const data = await safeJson(response, 'monitoring');

  if (!Array.isArray(data.results)) {
    throw new Error('Data belum dapat ditampilkan. Silakan coba kembali nanti.');
  }

  return data.results;
}
