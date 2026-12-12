import {
  getCollectionNotifications,
  markCollectionNotificationRead,
  markAllCollectionNotificationsRead,
  NotificationRequestError,
} from '../services/notificationService.js';

import {
  subscribeAuthChanges,
} from '../services/authService.js';

import {
  isCollectionActor,
} from './collectionLifecycle.js';


const OPERATIONAL_ROLES = new Set([
  'petugas',
  'pengelola',
]);

const PAGE_SIZE = 50;

export const NOTIFICATION_REFRESH_INTERVAL = 60000;


function createInitialState() {

  return {
    notifications: [],
    unreadCount: null,
    totalCount: null,
    hasMore: false,
    nextOffset: 0,

    loading: false,
    refreshing: false,
    loadingMore: false,

    markingIds: [],
    markingAll: false,

    error: '',
    mutationError: '',

    sessionValid: false,
    sessionInvalidated: false,

    initialized: false,
    stale: false,
    lastUpdatedAt: null,
  };
}


function normalizeActor(value) {

  return isCollectionActor(value)
    ? value.toLowerCase()
    : null;
}


function isSessionError(error) {

  return (
    error instanceof NotificationRequestError &&
    [401, 403].includes(error.status)
  );
}


function getErrorMessage(error, operation) {

  if (
    error instanceof NotificationRequestError &&
    typeof error.message === 'string' &&
    error.message
  ) {

    return error.message;
  }

  return operation === 'mutation'
    ? 'Status baca notifikasi belum dapat disinkronkan. Silakan perbarui notifikasi.'
    : 'Notifikasi pengangkutan sementara tidak tersedia. Silakan coba kembali.';
}


// Framework-independent notification state management.

export function createCollectionNotificationStore({

  userId,

  role,

  api = {
    getCollectionNotifications,
    markCollectionNotificationRead,
    markAllCollectionNotificationsRead,
  },

  subscribeSession = subscribeAuthChanges,

} = {}) {

  const actor = normalizeActor(userId);

  const enabled = (
    actor !== null &&
    OPERATIONAL_ROLES.has(role)
  );

  const listeners = new Set();

  let state = createInitialState();

  let active = false;

  let invalidated = false;

  let generation = 0;

  let unsubscribeSession = null;

  let currentOperation = null;


  function publish(changes) {

    state = {
      ...state,
      ...changes,
    };

    for (const listener of [...listeners]) {
      listener();
    }
  }


  function resetState(changes = {}) {

    publish({
      ...createInitialState(),
      ...changes,
    });
  }


  function getSnapshot() {

    return state;
  }


  function subscribe(listener) {

    listeners.add(listener);

    return () => {
      listeners.delete(listener);
    };
  }


  function cancelCurrentOperation() {

    generation += 1;

    if (currentOperation) {

      currentOperation.controller.abort();

      currentOperation = null;
    }
  }


  function invalidateSession() {

    if (!active || invalidated) return;

    invalidated = true;

    cancelCurrentOperation();

    resetState({
      sessionInvalidated: true,
      error: 'Sesi atau hak akses akun telah berubah. Silakan masuk kembali.',
    });
  }


  function handleAuthChange(event, session) {

    if (!active || invalidated) return;

    // Keep auth callbacks synchronous.
    // Never invoke Supabase session APIs here.

    if (
      event === 'SIGNED_OUT' ||
      !session?.access_token ||
      normalizeActor(session.user?.id) !== actor
    ) {

      invalidateSession();
    }
  }


  function beginOperation(type) {

    if (
      !enabled ||
      !active ||
      invalidated ||
      currentOperation
    ) {

      return null;
    }

    const operation = {
      type,
      generation,
      controller: new AbortController(),
    };

    currentOperation = operation;

    return operation;
  }


  function isCurrent(operation) {

    return (
      active &&
      !invalidated &&
      currentOperation === operation &&
      generation === operation.generation &&
      !operation.controller.signal.aborted
    );
  }


  function finishOperation(operation) {

    if (!isCurrent(operation)) return;

    currentOperation = null;

    publish({
      loading: false,
      refreshing: false,
      loadingMore: false,
      markingIds: [],
      markingAll: false,
    });
  }


  function requestOptions(operation) {

    return {
      expectedUserId: actor,
      expectedRole: role,
      signal: operation.controller.signal,
    };
  }


  function applyPage(result, append = false) {

    const notifications = append
      ? [
          ...state.notifications,
          ...result.results,
        ]
      : [...result.results];

    publish({
      notifications,

      unreadCount: result.jumlah_belum_dibaca,

      totalCount: result.total_notifikasi,

      hasMore: result.has_more,

      nextOffset: result.offset + result.results.length,

      initialized: true,

      sessionValid: true,

      sessionInvalidated: false,

      stale: false,

      error: '',

      lastUpdatedAt: Date.now(),
    });
  }


  function handleFailure(
    error,
    operation,
    context
  ) {

    if (!isCurrent(operation)) return;

    if (isSessionError(error)) {

      invalidateSession();

      return;
    }

    if (error?.name === 'AbortError') return;

    if (context === 'mutation') {

      publish({
        mutationError: getErrorMessage(
          error,
          'mutation'
        ),
        stale: state.initialized,
      });

      return;
    }

    publish({
      error: getErrorMessage(error, 'list'),
      stale: state.initialized,
    });
  }


  async function fetchFirstPage(operation) {

    const result = await api.getCollectionNotifications({

      ...requestOptions(operation),

      limit: PAGE_SIZE,

      offset: 0,
    });

    if (!isCurrent(operation)) return false;

    applyPage(result);

    return true;
  }


  async function refresh() {

    const operation = beginOperation('refresh');

    if (!operation) return false;

    publish({
      loading: !state.initialized,
      refreshing: state.initialized,
      error: '',
    });

    try {

      return await fetchFirstPage(operation);

    } catch (error) {

      handleFailure(
        error,
        operation,
        'list'
      );

      return false;

    } finally {

      finishOperation(operation);
    }
  }


  async function loadMore() {

    if (
      !state.initialized ||
      !state.sessionValid ||
      !state.hasMore
    ) {

      return false;
    }

    const operation = beginOperation('pagination');

    if (!operation) return false;

    publish({
      loadingMore: true,
      error: '',
    });

    try {

      const result = await api.getCollectionNotifications({

        ...requestOptions(operation),

        limit: PAGE_SIZE,

        offset: state.nextOffset,
      });

      if (!isCurrent(operation)) return false;

      const existingIds = new Set(
        state.notifications.map(
          item => item.id_notifikasi
        )
      );

      const duplicate = result.results.some(
        item => existingIds.has(
          item.id_notifikasi
        )
      );

      // Offset pagination may shift when new notifications
      // arrive. Refresh the first page instead of appending
      // inconsistent results.

      if (
        duplicate ||
        result.total_notifikasi !== state.totalCount
      ) {

        return await fetchFirstPage(operation);
      }

      applyPage(result, true);

      return true;

    } catch (error) {

      handleFailure(
        error,
        operation,
        'list'
      );

      return false;

    } finally {

      finishOperation(operation);
    }
  }


  async function synchronizeAfterMutation(operation) {

    if (!isCurrent(operation)) return false;

    publish({
      refreshing: true,
      error: '',
    });

    try {

      return await fetchFirstPage(operation);

    } catch (error) {

      handleFailure(
        error,
        operation,
        'list'
      );

      if (isCurrent(operation)) {

        publish({
          stale: true,
        });
      }

      return false;
    }
  }


  async function markRead(notificationId) {

    if (
      !state.sessionValid ||
      !state.initialized
    ) {

      return null;
    }

    const notification = state.notifications.find(
      item => item.id_notifikasi === notificationId
    );

    if (!notification || notification.sudah_dibaca) {

      return null;
    }

    const operation = beginOperation('read');

    if (!operation) return null;

    publish({
      markingIds: [notificationId],
      mutationError: '',
    });

    try {

      const result =
        await api.markCollectionNotificationRead({

          ...requestOptions(operation),

          notificationId,
        });

      if (!isCurrent(operation)) return null;

      // Apply only server-confirmed individual read state.
      // Do not guess the global unread count.

      publish({

        notifications: state.notifications.map(
          item => (
            item.id_notifikasi === notificationId
              ? {
                  ...item,
                  sudah_dibaca: result.sudah_dibaca,
                  waktu_dibaca: result.waktu_dibaca,
                }
              : item
          )
        ),

        stale: true,
      });

      const refreshed =
        await synchronizeAfterMutation(operation);

      if (!isCurrent(operation)) return null;

      return {
        result,
        refreshed,
      };

    } catch (error) {

      handleFailure(
        error,
        operation,
        'mutation'
      );

      return null;

    } finally {

      finishOperation(operation);
    }
  }


  async function markAllRead() {

    if (
      !state.sessionValid ||
      !state.initialized ||
      state.unreadCount === 0
    ) {

      return null;
    }

    const operation = beginOperation('read-all');

    if (!operation) return null;

    publish({
      markingAll: true,
      mutationError: '',
    });

    try {

      const result =
        await api.markAllCollectionNotificationsRead(
          requestOptions(operation)
        );

      if (!isCurrent(operation)) return null;

      // The backend returns the number of new receipts,
      // not the latest global unread total.
      // Always refresh instead of forcing unreadCount to 0.

      publish({
        stale: true,
      });

      const refreshed =
        await synchronizeAfterMutation(operation);

      if (!isCurrent(operation)) return null;

      return {
        result,
        refreshed,
      };

    } catch (error) {

      handleFailure(
        error,
        operation,
        'mutation'
      );

      return null;

    } finally {

      finishOperation(operation);
    }
  }


  function clearMutationError() {

    if (!active || invalidated) return;

    publish({
      mutationError: '',
    });
  }


  function stop() {

    active = false;

    cancelCurrentOperation();

    const unsubscribe = unsubscribeSession;

    unsubscribeSession = null;

    if (typeof unsubscribe === 'function') {

      unsubscribe();
    }

    resetState();
  }


  function start() {

    if (!enabled || active) return;

    active = true;

    invalidated = false;

    generation += 1;

    resetState({
      loading: true,
    });

    try {

      unsubscribeSession = subscribeSession(
        handleAuthChange
      );

    } catch {

      invalidateSession();

      return;
    }

    if (!invalidated) {

      void refresh();
    }
  }


  return {
    enabled,

    getSnapshot,

    subscribe,

    start,

    stop,

    refresh,

    loadMore,

    markRead,

    markAllRead,

    clearMutationError,
  };
}
