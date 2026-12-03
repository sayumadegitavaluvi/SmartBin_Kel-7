import { getAppMessage, safeFetch, getAuthMessage, safeJson } from './appMessages.js';

import { getInternalSession } from './authService';

async function internalRequest(path, options = {}, photo = false) {
  const session = await getInternalSession();

  if (!session?.access_token) {
    throw new Error('Silakan login kembali.');
  }

  const response = await safeFetch(path, {
    ...options,
    cache: 'no-store',
    credentials: 'omit',
    headers: {
      Authorization: `Bearer ${session.access_token}`,
      Accept: photo ? '*/*' : 'application/json',
      ...options.headers,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null);

    throw new Error(
      getAppMessage(
        response.status,
        photo ? 'photo' : 'report',
        body?.detail
      )
    );
  }

  return photo ? response.blob() : safeJson(response, 'report');
}

export function getInternalReports(limit = 50, offset = 0) {
  return internalRequest(
    `/api/reports/internal/?limit=${limit}&offset=${offset}`
  );
}

export function getInternalReport(id) {
  return internalRequest(`/api/reports/internal/${id}/`);
}

export function updateReportStatus(id, payload) {
  return internalRequest(
    `/api/reports/internal/${id}/status/`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }
  );
}

export function reviewReport(id, payload) {
  return internalRequest(
    `/api/reports/internal/${id}/review/`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }
  );
}

export function getInternalReportPhoto(id) {
  return internalRequest(
    `/api/reports/internal/${id}/photo/`,
    {},
    true
  );
}
