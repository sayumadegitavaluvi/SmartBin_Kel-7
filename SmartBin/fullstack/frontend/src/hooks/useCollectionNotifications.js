import {
  useEffect,
  useMemo,
  useSyncExternalStore,
} from 'react';

import {
  createCollectionNotificationStore,
  NOTIFICATION_REFRESH_INTERVAL,
} from '../utils/collectionNotificationStore.js';


// React adapter for collection notification state.

export function useCollectionNotifications({

  userId,

  role,

} = {}) {

  const store = useMemo(

    () => createCollectionNotificationStore({
      userId,
      role,
    }),

    [userId, role]
  );

  const state = useSyncExternalStore(
    store.subscribe,
    store.getSnapshot,
    store.getSnapshot
  );


  useEffect(() => {

    if (!store.enabled) return undefined;

    store.start();

    function refreshWhenVisible() {

      if (
        document.visibilityState === 'visible'
      ) {

        void store.refresh();
      }
    }

    const intervalId = window.setInterval(
      refreshWhenVisible,
      NOTIFICATION_REFRESH_INTERVAL
    );

    document.addEventListener(
      'visibilitychange',
      refreshWhenVisible
    );

    window.addEventListener(
      'focus',
      refreshWhenVisible
    );

    return () => {

      window.clearInterval(intervalId);

      document.removeEventListener(
        'visibilitychange',
        refreshWhenVisible
      );

      window.removeEventListener(
        'focus',
        refreshWhenVisible
      );

      store.stop();
    };

  }, [store]);


  const busy = (

    state.loading ||

    state.refreshing ||

    state.loadingMore ||

    state.markingIds.length > 0 ||

    state.markingAll
  );


  return {

    ...state,

    enabled: store.enabled,

    busy,

    refresh: store.refresh,

    loadMore: store.loadMore,

    markRead: store.markRead,

    markAllRead: store.markAllRead,

    clearMutationError: store.clearMutationError,
  };
}
