import {
  getAppMessage,
  safeFetch,
  safeJson,
} from './appMessages.js';

import { getInternalSession } from './authService.js';

import {
  isCollectionActor,
} from '../utils/collectionLifecycle.js';


// Notification API endpoints.

const NOTIFICATION_PATH = '/api/notifications/collections/';

const READ_PATH = `${NOTIFICATION_PATH}read/`;

const READ_ALL_PATH = `${NOTIFICATION_PATH}read-all/`;

const OPERATIONAL_ROLES = new Set([
  'petugas',
  'pengelola',
]);

const MAX_BIGINT = 9223372036854775807n;


// Safe notification request errors.

export class NotificationRequestError extends Error {

  constructor(message, status = 0, code = '') {

    super(message);

    this.name = 'NotificationRequestError';

    this.status = status;

    this.code = code;
  }
}


function invalidResponse() {

  return new NotificationRequestError(
    'Respons notifikasi tidak dapat diverifikasi. Silakan muat ulang notifikasi.',
    0,
    'invalid_notification_response'
  );
}


function getNotificationMessage(status, operation) {

  if (status === 400) {

    return operation === 'list'
      ? 'Parameter daftar notifikasi tidak valid.'
      : 'Permintaan status baca notifikasi tidak valid.';
  }

  if (status === 404) {

    return 'Notifikasi pengangkutan tidak ditemukan.';
  }

  if (status === 503) {

    return operation === 'list'
      ? 'Notifikasi pengangkutan sementara tidak tersedia.'
      : 'Status baca notifikasi sementara tidak dapat disimpan.';
  }

  return getAppMessage(status, 'notification');
}


// Request identity and role validation.

function validateExpectedIdentity(
  expectedUserId,
  expectedRole
) {

  if (!isCollectionActor(expectedUserId)) {

    throw new NotificationRequestError(
      'Identitas pengguna tidak valid. Silakan masuk kembali.',
      401,
      'invalid_notification_actor'
    );
  }

  if (!OPERATIONAL_ROLES.has(expectedRole)) {

    throw new NotificationRequestError(
      'Notifikasi operasional hanya tersedia untuk Petugas dan Pengelola.',
      403,
      'notification_role_denied'
    );
  }
}


function matchesActor(actual, expected) {

  return (
    isCollectionActor(actual) &&
    isCollectionActor(expected) &&
    actual.toLowerCase() === expected.toLowerCase()
  );
}


function ensureActiveSignal(signal) {

  if (signal?.aborted) {

    throw new DOMException(
      'Permintaan dibatalkan.',
      'AbortError'
    );
  }
}


async function getVerifiedSession(
  expectedUserId,
  signal
) {

  ensureActiveSignal(signal);

  let session;

  try {

    session = await getInternalSession();

  } catch (error) {

    if (error?.name === 'AbortError') throw error;

    ensureActiveSignal(signal);

    throw new NotificationRequestError(
      'Sesi pengguna tidak dapat diverifikasi. Silakan masuk kembali.',
      401,
      'notification_session_unavailable'
    );
  }

  ensureActiveSignal(signal);

  if (
    typeof session?.access_token !== 'string' ||
    !session.access_token.trim()
  ) {

    throw new NotificationRequestError(
      getAppMessage(401, 'auth'),
      401,
      'authentication_required'
    );
  }

  if (
    !matchesActor(
      session.user?.id,
      expectedUserId
    )
  ) {

    throw new NotificationRequestError(
      'Sesi akun telah berubah. Silakan masuk kembali sebelum melanjutkan.',
      401,
      'notification_session_mismatch'
    );
  }

  return session;
}


// Notification identity and response validators.

function isObject(value) {

  return (
    value !== null &&
    typeof value === 'object' &&
    !Array.isArray(value)
  );
}


function isNonNegativeInteger(value) {

  return (
    Number.isSafeInteger(value) &&
    value >= 0
  );
}


function isNonEmptyString(value) {

  return (
    typeof value === 'string' &&
    value.trim().length > 0
  );
}


function isValidDate(value) {

  if (
    typeof value !== 'string' ||
    !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value) ||
    value.startsWith('0000-')
  ) {

    return false;
  }

  const date = new Date(
    `${value}T00:00:00.000Z`
  );

  return (
    Number.isFinite(date.getTime()) &&
    date.toISOString().slice(0, 10) === value
  );
}


function isValidTimestamp(value) {

  if (
    typeof value !== 'string' ||
    !/^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})$/.test(value)
  ) {

    return false;
  }

  if (!isValidDate(value.slice(0, 10))) {

    return false;
  }

  const hours = Number(value.slice(11, 13));

  const minutes = Number(value.slice(14, 16));

  const seconds = Number(value.slice(17, 19));

  return (
    hours <= 23 &&
    minutes <= 59 &&
    seconds <= 59 &&
    Number.isFinite(Date.parse(value))
  );
}


function isNotificationId(value) {

  if (typeof value !== 'string') {

    return false;
  }

  const match = value.match(
    /^collection-missed:([0-9]{4}-[0-9]{2}-[0-9]{2}):([1-9][0-9]{0,18})$/
  );

  return (
    match !== null &&
    match[0] === value &&
    isValidDate(match[1]) &&
    BigInt(match[2]) <= MAX_BIGINT
  );
}


function validateNotificationItem(item) {

  if (
    !isObject(item) ||
    !isNotificationId(item.id_notifikasi) ||
    item.jenis_notifikasi !== 'collection_missed' ||
    item.status_pemeriksaan !== 'missed' ||
    !Number.isSafeInteger(item.id_tong) ||
    item.id_tong < 1 ||
    !isNonEmptyString(item.kode_tong) ||
    !isValidDate(item.tanggal_pengangkutan) ||
    !isValidTimestamp(item.waktu_notifikasi) ||
    !isNonEmptyString(item.judul) ||
    !isNonEmptyString(item.pesan) ||
    typeof item.sudah_dibaca !== 'boolean'
  ) {

    throw invalidResponse();
  }

  const expectedId =
    `collection-missed:${item.tanggal_pengangkutan}:${item.id_tong}`;

  if (item.id_notifikasi !== expectedId) {

    throw invalidResponse();
  }

  if (item.sudah_dibaca) {

    if (
      !isValidTimestamp(item.waktu_dibaca) ||
      Date.parse(item.waktu_dibaca) <
        Date.parse(item.waktu_notifikasi)
    ) {

      throw invalidResponse();
    }

  } else if (item.waktu_dibaca !== null) {

    throw invalidResponse();
  }

  return item;
}


function validateListResponse(
  result,
  limit,
  offset
) {

  if (
    !isObject(result) ||
    !Array.isArray(result.results) ||
    !isNonNegativeInteger(
      result.jumlah_notifikasi
    ) ||
    !isNonNegativeInteger(
      result.total_notifikasi
    ) ||
    !isNonNegativeInteger(
      result.jumlah_belum_dibaca
    ) ||
    result.limit !== limit ||
    result.offset !== offset ||
    typeof result.has_more !== 'boolean'
  ) {

    throw invalidResponse();
  }

  const total = result.total_notifikasi;

  const unread = result.jumlah_belum_dibaca;

  const pageCount = result.results.length;

  const expectedPageCount = Math.min(
    limit,
    Math.max(0, total - offset)
  );

  if (
    result.jumlah_notifikasi !== pageCount ||
    pageCount !== expectedPageCount ||
    unread > total ||
    result.has_more !== (
      offset + pageCount < total
    )
  ) {

    throw invalidResponse();
  }

  const identities = new Set();

  let pageUnread = 0;

  for (const item of result.results) {

    validateNotificationItem(item);

    if (identities.has(item.id_notifikasi)) {

      throw invalidResponse();
    }

    identities.add(item.id_notifikasi);

    if (!item.sudah_dibaca) {

      pageUnread += 1;
    }
  }

  if (
    pageUnread > unread ||
    pageCount - pageUnread > total - unread
  ) {

    throw invalidResponse();
  }

  return result;
}


function validateReadResponse(
  result,
  notificationId
) {

  if (
    !isObject(result) ||
    result.id_notifikasi !== notificationId ||
    result.sudah_dibaca !== true ||
    typeof result.baru_dibaca !== 'boolean' ||
    !isValidTimestamp(result.waktu_dibaca)
  ) {

    throw invalidResponse();
  }

  return result;
}


function validateReadAllResponse(result) {

  if (
    !isObject(result) ||
    !isNonNegativeInteger(
      result.jumlah_baru_dibaca
    )
  ) {

    throw invalidResponse();
  }

  return result;
}


// Shared authenticated API request.

async function notificationRequest(
  path,
  options,
  operation,
  expectedUserId,
  expectedRole
) {

  validateExpectedIdentity(
    expectedUserId,
    expectedRole
  );

  const signal = options.signal;

  const session = await getVerifiedSession(
    expectedUserId,
    signal
  );

  const response = await safeFetch(path, {

    ...options,

    cache: 'no-store',

    credentials: 'same-origin',

    redirect: 'error',

    headers: {

      ...options.headers,

      Authorization:
        `Bearer ${session.access_token}`,

      Accept: 'application/json',
    },
  });

  ensureActiveSignal(signal);

  // Reject responses belonging to a previous account.

  await getVerifiedSession(
    expectedUserId,
    signal
  );

  if (!response.ok) {

    throw new NotificationRequestError(
      getNotificationMessage(
        response.status,
        operation
      ),
      response.status,
      'notification_request_failed'
    );
  }

  let result;

  try {

    result = await safeJson(
      response,
      'notification'
    );

  } catch (error) {

    if (error?.name === 'AbortError') throw error;

    ensureActiveSignal(signal);

    throw invalidResponse();
  }

  // JSON parsing is asynchronous, so verify identity again.

  await getVerifiedSession(
    expectedUserId,
    signal
  );

  ensureActiveSignal(signal);

  if (!isObject(result)) {

    throw invalidResponse();
  }

  if (result.role !== expectedRole) {

    throw new NotificationRequestError(
      'Hak akses akun telah berubah. Silakan masuk kembali.',
      403,
      'notification_role_mismatch'
    );
  }

  return result;
}


// GET: list notifications and global unread count.

export async function getCollectionNotifications({

  limit = 50,

  offset = 0,

  signal,

  expectedUserId,

  expectedRole,

} = {}) {

  validateExpectedIdentity(
    expectedUserId,
    expectedRole
  );

  if (
    !Number.isInteger(limit) ||
    limit < 1 ||
    limit > 100 ||
    !Number.isInteger(offset) ||
    offset < 0 ||
    offset > 1000000
  ) {

    throw new NotificationRequestError(
      'Parameter daftar notifikasi tidak valid.',
      400,
      'invalid_notification_pagination'
    );
  }

  const query = new URLSearchParams({

    limit: String(limit),

    offset: String(offset),
  });

  const result = await notificationRequest(

    `${NOTIFICATION_PATH}?${query.toString()}`,

    {
      method: 'GET',
      signal,
    },

    'list',

    expectedUserId,

    expectedRole
  );

  return validateListResponse(
    result,
    limit,
    offset
  );
}


// POST: mark one notification as read.

export async function markCollectionNotificationRead({

  notificationId,

  signal,

  expectedUserId,

  expectedRole,

} = {}) {

  validateExpectedIdentity(
    expectedUserId,
    expectedRole
  );

  if (!isNotificationId(notificationId)) {

    throw new NotificationRequestError(
      'Identitas notifikasi tidak valid.',
      400,
      'invalid_notification_id'
    );
  }

  const result = await notificationRequest(

    READ_PATH,

    {
      method: 'POST',

      signal,

      headers: {
        'Content-Type': 'application/json',
      },

      body: JSON.stringify({
        id_notifikasi: notificationId,
      }),
    },

    'read',

    expectedUserId,

    expectedRole
  );

  return validateReadResponse(
    result,
    notificationId
  );
}


// POST: mark all notifications as read.

export async function markAllCollectionNotificationsRead({

  signal,

  expectedUserId,

  expectedRole,

} = {}) {

  validateExpectedIdentity(
    expectedUserId,
    expectedRole
  );

  const result = await notificationRequest(

    READ_ALL_PATH,

    {
      method: 'POST',

      signal,

      headers: {
        'Content-Type': 'application/json',
      },

      body: JSON.stringify({}),
    },

    'read-all',

    expectedUserId,

    expectedRole
  );

  return validateReadAllResponse(result);
}
