import {
  getAppMessage,
  safeFetch,
  safeJson,
} from './appMessages.js';

import { getInternalSession } from './authService.js';

import {
  isCollectionActor,
} from '../utils/collectionLifecycle.js';

const CONFIRM_PATH = '/api/collections/confirm/';
const HISTORY_PATH = '/api/collections/history/';

export class CollectionRequestError extends Error {
  constructor(message, status = 0, code = '') {
    super(message);

    this.name = 'CollectionRequestError';
    this.status = status;
    this.code = code;
  }
}

function getCollectionMessage(status, code, context) {
  if (status === 409) {
    if (code === 'collection_bin_not_eligible') {
      return 'Konfirmasi hanya tersedia untuk tong fisik aktif.';
    }

    if (code === 'collection_already_confirmed') {
      return 'Pengangkutan tong ini sudah dikonfirmasi hari ini.';
    }
  }

  if (status === 400) {
    return context === 'confirmation'
      ? 'Periksa kembali data konfirmasi pengangkutan.'
      : 'Parameter riwayat pengangkutan tidak valid.';
  }

  if (status === 404 && context === 'confirmation') {
    return 'Tong sampah tidak ditemukan.';
  }

  if (status === 503) {
    return context === 'confirmation'
      ? 'Layanan konfirmasi pengangkutan sementara tidak tersedia.'
      : 'Riwayat pengangkutan sementara tidak tersedia.';
  }

  return getAppMessage(status, 'collection');
}

function validateExpectedActor(expectedUserId) {
  if (expectedUserId === undefined) {
    return;
  }

  if (!isCollectionActor(expectedUserId)) {
    throw new CollectionRequestError(
      'Identitas pengguna tidak valid. Silakan masuk kembali.',
      401,
      'invalid_collection_actor'
    );
  }
}


function matchesCollectionActor(actual, expected) {
  return (
    isCollectionActor(actual) &&
    isCollectionActor(expected) &&
    actual.toLowerCase() === expected.toLowerCase()
  );
}


async function collectionRequest(
  path,
  options,
  context,
  expectedUserId
) {
  validateExpectedActor(expectedUserId);

  const session = await getInternalSession();

  if (!session?.access_token) {
    throw new CollectionRequestError(
      getAppMessage(401, 'auth'),
      401,
      'authentication_required'
    );
  }

  if (
    expectedUserId !== undefined &&
    !matchesCollectionActor(
      session.user?.id,
      expectedUserId
    )
  ) {
    throw new CollectionRequestError(
      'Sesi akun telah berubah. Silakan masuk kembali sebelum melanjutkan.',
      401,
      'collection_session_mismatch'
    );
  }

  const response = await safeFetch(path, {
    ...options,
    cache: 'no-store',
    credentials: 'same-origin',
    headers: {
      ...options.headers,
      Authorization: `Bearer ${session.access_token}`,
      Accept: 'application/json',
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null);

    const code =
      typeof body?.code === 'string'
        ? body.code
        : '';

    throw new CollectionRequestError(
      (
        response.status === 409 &&
        code === 'collection_date_changed'
          ? 'Tanggal pengangkutan telah berubah. Silakan muat ulang halaman dan lakukan konfirmasi kembali.'
          : getCollectionMessage(
              response.status,
              code,
              context
            )
      ),
      response.status,
      code
    );
  }

  return safeJson(response, 'collection');
}

export async function confirmCollection(
  idTong,
  catatan = '',
  expectedUserId,
  expectedCollectionDate
) {
  validateExpectedActor(expectedUserId);

  if (
    !Number.isSafeInteger(idTong) ||
    idTong < 1
  ) {
    throw new CollectionRequestError(
      'ID tong tidak valid.',
      400,
      'invalid_bin_id'
    );
  }

  if (
    typeof catatan !== 'string' ||
    Array.from(catatan).length > 1000 ||
    catatan.includes('\0')
  ) {
    throw new CollectionRequestError(
      'Catatan tidak valid atau melebihi 1000 karakter.',
      400,
      'invalid_note'
    );
  }

  const validDate =
    typeof expectedCollectionDate === 'string' &&
    /^\d{4}-\d{2}-\d{2}$/.test(expectedCollectionDate) &&
    !expectedCollectionDate.startsWith('0000-') &&
    Number.isFinite(
      Date.parse(`${expectedCollectionDate}T00:00:00Z`)
    ) &&
    new Date(`${expectedCollectionDate}T00:00:00Z`)
      .toISOString().slice(0, 10) === expectedCollectionDate;

  if (!validDate) {
    throw new CollectionRequestError(
      'Tanggal pengangkutan tidak valid.',
      400,
      'invalid_collection_date'
    );
  }

  const payload = {
    id_tong: idTong,
    expected_collection_date: expectedCollectionDate,
  };

  const note = catatan.trim();

  if (note) {
    payload.catatan = note;
  }

  const result = await collectionRequest(
    CONFIRM_PATH,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    },
    'confirmation',
    expectedUserId
  );

  if (
    !result?.confirmation ||
    typeof result.confirmation !== 'object' ||
    Array.isArray(result.confirmation) ||
    result.confirmation.id_tong !== idTong ||
    result.confirmation.tanggal_pengangkutan !==
      expectedCollectionDate ||
    !Number.isSafeInteger(
      result.confirmation.id_konfirmasi
    ) ||
    result.confirmation.id_konfirmasi < 1
  ) {
    throw new CollectionRequestError(
      'Respons konfirmasi tidak dapat diverifikasi. Periksa riwayat sebelum mencoba kembali.',
      0,
      'invalid_confirmation_response'
    );
  }

  if (
    expectedUserId !== undefined &&
    !matchesCollectionActor(
      result.confirmation.id_petugas,
      expectedUserId
    )
  ) {
    throw new CollectionRequestError(
      'Identitas pada respons konfirmasi tidak dapat diverifikasi. Periksa riwayat sebelum mencoba kembali.',
      0,
      'collection_response_actor_mismatch'
    );
  }

  return result;
}

export async function getCollectionHistory(
  limit = 50,
  offset = 0,
  signal,
  expectedUserId
) {
  validateExpectedActor(expectedUserId);

  if (
    !Number.isInteger(limit) ||
    limit < 1 ||
    limit > 100 ||
    !Number.isInteger(offset) ||
    offset < 0 ||
    offset > 1000000
  ) {
    throw new CollectionRequestError(
      'Parameter riwayat pengangkutan tidak valid.',
      400,
      'invalid_pagination'
    );
  }

  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });

  const result = await collectionRequest(
    `${HISTORY_PATH}?${query.toString()}`,
    {
      method: 'GET',
      signal,
    },
    'history',
    expectedUserId
  );

  if (
    !result ||
    !Array.isArray(result.results) ||
    typeof result.has_more !== 'boolean'
  ) {
    throw new CollectionRequestError(
      'Respons riwayat pengangkutan tidak valid.',
      0,
      'invalid_history_response'
    );
  }

  return result;
}
