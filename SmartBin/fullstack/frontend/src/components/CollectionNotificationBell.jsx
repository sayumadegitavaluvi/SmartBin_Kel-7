import {
  useCallback,
  useId,
  useState,
} from 'react';

import {
  useCollectionNotifications,
} from '../hooks/useCollectionNotifications.js';

import {
  isCollectionActor,
} from '../utils/collectionLifecycle.js';

import CollectionNotificationPanel
  from './CollectionNotificationPanel.jsx';


function OperationalNotificationBell({

  userId,
  role,

}) {

  const state = useCollectionNotifications({
    userId,
    role,
  });

  const panelId = useId();

  const [anchor, setAnchor] =
    useState(null);

  const open = (
    anchor !== null &&
    !state.sessionInvalidated
  );

  const closePanel = useCallback(() => {

    setAnchor(null);

  }, []);


  if (
    !state.enabled ||
    state.sessionInvalidated
  ) {
    return null;
  }


  const unread = state.unreadCount;

  const hasUnread = (
    Number.isSafeInteger(unread) &&
    unread > 0
  );

  const badge = unread > 99
    ? '99+'
    : String(unread);


  const accessibleLabel = unread === null
    ? 'Notifikasi, jumlah belum dibaca belum tersedia'
    : `Notifikasi, ${unread} belum dibaca`;


  function togglePanel(event) {

    if (open) {

      closePanel();

      return;
    }

    setAnchor(event.currentTarget);

    if (!state.busy) {

      void state.refresh();
    }
  }


  return (
    <div className="sb-cn-host">

      <button
        type="button"
        className={
          'sb-cn-bell' +
          (open ? ' is-open' : '') +
          (state.stale ? ' is-stale' : '')
        }
        aria-label={
          accessibleLabel +
          (state.stale
            ? ', data belum tersinkronisasi'
            : '')
        }
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={
          open ? panelId : undefined
        }
        title="Notifikasi pengangkutan"
        onClick={togglePanel}
      >

        <svg
          width="23"
          height="23"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          focusable="false"
        >

          <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9Z" />

          <path d="M10 21h4" />

        </svg>

        {hasUnread && (
          <span
            className="sb-cn-badge"
            aria-hidden="true"
          >
            {badge}
          </span>
        )}

      </button>

      {open && (

        <CollectionNotificationPanel
          state={state}
          role={role}
          anchor={anchor}
          panelId={panelId}
          onClose={closePanel}
        />

      )}

    </div>
  );
}


export default function CollectionNotificationBell({

  userId,
  role,

}) {

  if (
    !isCollectionActor(userId) ||
    !['petugas', 'pengelola'].includes(role)
  ) {
    return null;
  }

  const actor = userId.toLowerCase();

  return (
    <OperationalNotificationBell
      key={`${role}:${actor}`}
      userId={actor}
      role={role}
    />
  );
}
