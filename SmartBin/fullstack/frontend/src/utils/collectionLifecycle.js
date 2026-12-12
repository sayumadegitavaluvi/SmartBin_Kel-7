/* SMARTBIN S7 - Collection lifecycle state */

const STORAGE_PREFIX = 'smartbin:collection:v1:';

const VALID_STATUSES = new Set([
  'pending',
  'confirmed',
  'duplicate',
  'uncertain',
]);

const memoryCache = new Map();

const collectionListeners = new Set();

export function subscribeCollectionStates(listener) {
  collectionListeners.add(listener);

  return () => {
    collectionListeners.delete(listener);
  };
}

function notifyCollectionStates() {
  for (const listener of collectionListeners) {
    listener();
  }
}


const jakartaFormatter = new Intl.DateTimeFormat(
  'en-CA',
  {
    timeZone: 'Asia/Jakarta',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }
);


export function getCollectionDate(
  value = Date.now()
) {
  const date = new Date(value);

  if (!Number.isFinite(date.getTime())) {
    return null;
  }

  const parts = Object.fromEntries(
    jakartaFormatter
      .formatToParts(date)
      .map(({ type, value: part }) => [
        type,
        part,
      ])
  );

  return `${parts.year}-${parts.month}-${parts.day}`;
}


export function isCollectionActor(userId) {
  return (
    typeof userId === 'string' &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
      .test(userId)
  );
}


function isCollectionDate(value) {
  if (
    typeof value !== 'string' ||
    !/^\d{4}-\d{2}-\d{2}$/.test(value)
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


export function getCollectionStateKey(
  userId,
  binId,
  date
) {
  if (
    !isCollectionActor(userId) ||
    !Number.isSafeInteger(binId) ||
    binId < 1 ||
    !isCollectionDate(date)
  ) {
    return null;
  }

  return (
    STORAGE_PREFIX +
    `${userId.toLowerCase()}:${binId}:${date}`
  );
}


function getStorage() {
  try {
    if (typeof window === 'undefined') {
      return null;
    }

    return window.sessionStorage;

  } catch {
    return null;
  }
}


function normalizeRecord(record, date) {
  if (
    !record ||
    typeof record !== 'object' ||
    Array.isArray(record) ||
    record.date !== date ||
    !VALID_STATUSES.has(record.status)
  ) {
    return null;
  }

  const result = {
    status: record.status,
    date,
  };

  if (record.status === 'confirmed') {
    if (
      typeof record.confirmedAt !== 'string' ||
      !Number.isFinite(
        Date.parse(record.confirmedAt)
      )
    ) {
      return null;
    }

    result.confirmedAt = record.confirmedAt;
  }

  return result;
}


function cloneRecord(record) {
  return record ? { ...record } : null;
}


export function readCollectionState(
  userId,
  binId,
  date
) {
  const key = getCollectionStateKey(
    userId,
    binId,
    date
  );

  if (!key) return null;

  if (memoryCache.has(key)) {
    return cloneRecord(
      memoryCache.get(key)
    );
  }

  const storage = getStorage();

  if (!storage) return null;

  try {
    const raw = storage.getItem(key);

    if (!raw) return null;

    let record = normalizeRecord(
      JSON.parse(raw),
      date
    );

    // A restored pending request may already have
    // reached the server before the page reloaded.
    if (record?.status === 'pending') {
      record = {
        status: 'uncertain',
        date,
      };

      // Restored pending state is exposed as uncertain.
      // Reading the snapshot does not modify storage.
    }

    return cloneRecord(record);

  } catch {
    return null;
  }
}


export function writeCollectionState(
  userId,
  binId,
  date,
  record
) {
  const key = getCollectionStateKey(
    userId,
    binId,
    date
  );

  const normalized = normalizeRecord(
    record,
    date
  );

  if (!key || !normalized) {
    return false;
  }

  memoryCache.set(key, normalized);

  const storage = getStorage();

  if (storage) {
    try {
      storage.setItem(
        key,
        JSON.stringify(normalized)
      );

    } catch {
      // In-memory state remains available.
    }
  }

  notifyCollectionStates();

  return true;
}


export function beginCollectionSubmission(
  userId,
  binId,
  date
) {
  const key = getCollectionStateKey(
    userId,
    binId,
    date
  );

  if (!key) return false;

  const current = readCollectionState(
    userId,
    binId,
    date
  );

  if (current) return false;

  return writeCollectionState(
    userId,
    binId,
    date,
    {
      status: 'pending',
      date,
    }
  );
}


export function clearCollectionState(
  userId,
  binId,
  date
) {
  const key = getCollectionStateKey(
    userId,
    binId,
    date
  );

  if (!key) return false;

  // Prevent an unavailable storage implementation
  // from restoring stale state in this runtime.
  memoryCache.set(key, null);

  notifyCollectionStates();

  const storage = getStorage();

  if (storage) {
    try {
      storage.removeItem(key);

    } catch {
      return false;
    }
  }

  return true;
}


export function pruneCollectionStates(
  userId,
  currentDate
) {
  if (
    !isCollectionActor(userId) ||
    !isCollectionDate(currentDate)
  ) {
    return false;
  }

  const prefix =
    STORAGE_PREFIX +
    `${userId.toLowerCase()}:`;

  function isExpired(key) {
    return (
      key.startsWith(prefix) &&
      isCollectionDate(key.slice(-10)) &&
      key.slice(-10) < currentDate
    );
  }

  // Keep unresolved in-memory submissions until
  // their originating requests have settled.
  for (const [key, record] of memoryCache) {
    if (
      isExpired(key) &&
      record?.status !== 'pending' &&
        record?.status !== 'uncertain'
    ) {
      memoryCache.delete(key);
    }
  }

  const storage = getStorage();

  function hasUnresolvedStoredState(key) {
    try {
      const raw = storage?.getItem(key);

      if (!raw) return false;

      const record = JSON.parse(raw);

      return (
        record?.status === 'pending' ||
        record?.status === 'uncertain'
      );
    } catch {
      // Preserve unreadable records conservatively.
      return true;
    }
  }

  if (storage) {
    try {
      const expired = [];

      for (
        let index = 0;
        index < storage.length;
        index++
      ) {
        const key = storage.key(index);

        if (
          key &&
          isExpired(key) &&
          memoryCache.get(key)?.status !== 'pending' &&
          memoryCache.get(key)?.status !== 'uncertain' &&
          !hasUnresolvedStoredState(key)
        ) {
          expired.push(key);
        }
      }

      for (const key of expired) {
        storage.removeItem(key);
      }

    } catch {
      notifyCollectionStates();
      return false;
    }
  }

  notifyCollectionStates();

  return true;
}


export function canConfirmCollection(bin, role) {
  return (
    role === 'petugas' &&
    Number.isSafeInteger(bin?.id_tong) &&
    bin.id_tong > 0 &&
    bin.jenis_tong === 'fisik' &&
    bin.status_aktif === true
  );
}
