import {
  useEffect,
  useId,
  useRef,
  useState,
} from 'react';

import {
  createPortal,
} from 'react-dom';

import CollectionNotificationDetail
  from './CollectionNotificationDetail.jsx';


const MOBILE_QUERY =
  '(max-width: 700px), ' +
  '(orientation: landscape) and ' +
  '(max-height: 500px) and (pointer: coarse)';


const dateFormatter = new Intl.DateTimeFormat(
  'id-ID',
  {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'Asia/Jakarta',
  }
);


function formatDate(value) {

  const date = new Date(
    `${value}T00:00:00Z`
  );

  return Number.isFinite(date.getTime())
    ? dateFormatter.format(date)
    : '—';
}


function CollectionNotificationRow({

  notification,
  onSelect,

}) {

  return (
    <button
      type="button"
      className={
        'sb-cn-item' +
        (
          notification.sudah_dibaca
            ? ''
            : ' is-unread'
        )
      }
      onClick={onSelect}
    >

      <span
        className="sb-cn-item-icon"
        aria-hidden="true"
      >
        <svg
          width="22"
          height="22"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M3 5h12v12H3z" />
          <path d="M15 9h4l3 4v4h-7" />
          <circle cx="7.5" cy="18" r="2" />
          <circle cx="18.5" cy="18" r="2" />
        </svg>
      </span>

      <span className="sb-cn-item-content">

        <strong>{notification.judul}</strong>

        <span>
          Tong {notification.kode_tong}
        </span>

        <time
          dateTime={
            notification.tanggal_pengangkutan
          }
        >
          {formatDate(
            notification.tanggal_pengangkutan
          )}
        </time>

        <span className="sb-cn-sr-only">
          {notification.sudah_dibaca
            ? 'Sudah dibaca'
            : 'Belum dibaca'}
        </span>

      </span>

      {!notification.sudah_dibaca && (
        <span
          className="sb-cn-unread-dot"
          aria-hidden="true"
        />
      )}

    </button>
  );
}


export default function CollectionNotificationPanel({

  state,
  role,
  anchor,
  panelId,
  onClose,

}) {

  const headingId = useId();

  const dialogRef = useRef(null);

  const closeRef = useRef(null);

  const listHeadingRef = useRef(null);

  const listReturnRef = useRef(false);

  const [selectedId, setSelectedId] =
    useState(null);

  const selected =
    state.notifications.find(
      item => item.id_notifikasi === selectedId
    ) || null;


  useEffect(() => {

    const dialog = dialogRef.current;

    if (!dialog) return undefined;

    const media = window.matchMedia(
      MOBILE_QUERY
    );

    let mobile = media.matches;

    let root = null;

    let previousInert = false;

    let previousOverflow = '';

    let mobileLocked = false;


    function lockMobileBackground() {

      if (mobileLocked) return;

      root = document.getElementById('root');

      previousOverflow =
        document.body.style.overflow;

      if (root && !root.contains(dialog)) {

        previousInert = root.inert;

        root.inert = true;

      } else {

        root = null;
      }

      document.body.style.overflow = 'hidden';

      mobileLocked = true;
    }


    function unlockMobileBackground() {

      if (!mobileLocked) return;

      if (root) {
        root.inert = previousInert;
      }

      document.body.style.overflow =
        previousOverflow;

      mobileLocked = false;

      root = null;
    }


    function positionPanel() {

      mobile = media.matches;

      if (mobile) {

        dialog.setAttribute(
          'aria-modal',
          'true'
        );

        dialog.style.removeProperty(
          '--sb-cn-top'
        );

        dialog.style.removeProperty(
          '--sb-cn-right'
        );

        lockMobileBackground();

        return;
      }

      unlockMobileBackground();

      dialog.removeAttribute('aria-modal');

      if (!anchor?.isConnected) return;

      const rect =
        anchor.getBoundingClientRect();

      dialog.style.setProperty(
        '--sb-cn-top',
        `${Math.max(12, rect.bottom + 10)}px`
      );

      dialog.style.setProperty(
        '--sb-cn-right',
        `${Math.max(
          12,
          document.documentElement.clientWidth -
            rect.right
        )}px`
      );
    }


    function onKeyDown(event) {

      if (event.key === 'Escape') {

        event.preventDefault();

        event.stopPropagation();

        onClose();

        return;
      }

      if (
        event.key !== 'Tab' ||
        !mobile
      ) {
        return;
      }

      const focusable = [
        ...dialog.querySelectorAll(
          'button:not([disabled]), ' +
          'a[href], ' +
          '[tabindex="0"]'
        ),
      ].filter(
        element =>
          element.getClientRects().length > 0
      );

      const first = focusable[0];

      const last =
        focusable[focusable.length - 1];

      if (!first) {

        event.preventDefault();

        dialog.focus();

        return;
      }

      if (!dialog.contains(
        document.activeElement
      )) {

        event.preventDefault();

        (
          event.shiftKey ? last : first
        ).focus();

      } else if (
        event.shiftKey &&
        document.activeElement === first
      ) {

        event.preventDefault();

        last.focus();

      } else if (
        !event.shiftKey &&
        document.activeElement === last
      ) {

        event.preventDefault();

        first.focus();
      }
    }


    function onPointerDown(event) {

      if (
        !mobile &&
        !dialog.contains(event.target) &&
        !anchor?.contains(event.target)
      ) {

        onClose();
      }
    }


    positionPanel();

    closeRef.current?.focus();

    window.addEventListener(
      'resize',
      positionPanel
    );

    window.addEventListener(
      'scroll',
      positionPanel,
      true
    );

    media.addEventListener(
      'change',
      positionPanel
    );

    document.addEventListener(
      'keydown',
      onKeyDown,
      true
    );

    document.addEventListener(
      'pointerdown',
      onPointerDown
    );


    return () => {

      window.removeEventListener(
        'resize',
        positionPanel
      );

      window.removeEventListener(
        'scroll',
        positionPanel,
        true
      );

      media.removeEventListener(
        'change',
        positionPanel
      );

      document.removeEventListener(
        'keydown',
        onKeyDown,
        true
      );

      document.removeEventListener(
        'pointerdown',
        onPointerDown
      );

      unlockMobileBackground();

      if (anchor?.isConnected) {

        anchor.focus({
          preventScroll: true,
        });
      }
    };

  }, [anchor, onClose]);


  useEffect(() => {

    if (
      selectedId === null &&
      listReturnRef.current
    ) {

      listReturnRef.current = false;

      listHeadingRef.current?.focus();
    }

  }, [selectedId]);


  if (state.sessionInvalidated) {
    return null;
  }


  function selectNotification(id) {

    state.clearMutationError();

    setSelectedId(id);
  }


  function backToList() {

    state.clearMutationError();

    listReturnRef.current = true;

    setSelectedId(null);
  }


  return createPortal(
    <div className="sb-cn-layer">

      <div
        className="sb-cn-backdrop"
        aria-hidden="true"
        onClick={onClose}
      />

      <section
        id={panelId}
        ref={dialogRef}
        className="sb-cn-panel"
        role="dialog"
        aria-labelledby={headingId}
        tabIndex={-1}
      >

        <header className="sb-cn-panel-header">

          <div>

            <h2 id={headingId}>
              Notifikasi
            </h2>

            <p aria-live="polite">
              {state.unreadCount === null
                ? 'Jumlah belum dibaca belum tersedia'
                : `${state.unreadCount} belum dibaca`}
            </p>

          </div>

          <button
            type="button"
            ref={closeRef}
            className="sb-cn-close"
            aria-label="Tutup panel notifikasi"
            onClick={onClose}
          >
            <span aria-hidden="true">×</span>
          </button>

        </header>

        {state.stale && (
          <div
            className="sb-cn-stale"
            role="status"
          >
            Data belum tersinkronisasi.
            Jumlah yang ditampilkan mungkin
            belum terbaru.
          </div>
        )}

        {state.error && (
          <div
            className="sb-cn-error"
            role="alert"
          >

            <p>{state.error}</p>

            <button
              type="button"
              className="sb-cn-action"
              disabled={state.busy}
              onClick={() => void state.refresh()}
            >
              Coba muat ulang
            </button>

          </div>
        )}

        <div
          className="sb-cn-panel-body"
          aria-busy={state.busy}
        >

          {selectedId !== null ? (

            <CollectionNotificationDetail
              key={selectedId}
              notification={selected}
              role={role}
              busy={state.busy}
              marking={
                state.markingIds.includes(
                  selectedId
                )
              }
              mutationError={state.mutationError}
              onMarkRead={state.markRead}
              onRefresh={state.refresh}
              onBack={backToList}
            />

          ) : (

            <>

              <div className="sb-cn-toolbar">

                <h3
                  ref={listHeadingRef}
                  tabIndex={-1}
                >
                  Riwayat notifikasi
                </h3>

                <button
                  type="button"
                  className="sb-cn-secondary-action"
                  disabled={state.busy}
                  onClick={() => void state.refresh()}
                >
                  {state.refreshing
                    ? 'Memperbarui...'
                    : 'Perbarui'}
                </button>

              </div>

              <button
                type="button"
                className="sb-cn-read-all"
                disabled={
                  state.busy ||
                  !state.sessionValid ||
                  !state.initialized ||
                  state.unreadCount === null ||
                  state.unreadCount === 0
                }
                onClick={() => {
                  void state.markAllRead();
                }}
              >
                {state.markingAll
                  ? 'Menyimpan status baca...'
                  : 'Tandai semua dibaca'}
              </button>

              {state.mutationError && (
                <div
                  className="sb-cn-error"
                  role="alert"
                >
                  <p>{state.mutationError}</p>
                </div>
              )}

              {state.loading && (
                <div
                  className="sb-cn-empty"
                  role="status"
                >
                  Memuat notifikasi...
                </div>
              )}

              {!state.loading &&
                state.initialized &&
                state.notifications.length === 0 && (

                <div className="sb-cn-empty">

                  <strong>
                    Belum ada notifikasi
                  </strong>

                  <p>
                    Notifikasi pengangkutan
                    akan ditampilkan di sini.
                  </p>

                </div>
              )}

              {state.notifications.length > 0 && (

                <ul className="sb-cn-list">

                  {state.notifications.map(
                    notification => (

                      <li
                        key={
                          notification.id_notifikasi
                        }
                      >

                        <CollectionNotificationRow
                          notification={notification}
                          onSelect={() =>
                            selectNotification(
                              notification.id_notifikasi
                            )
                          }
                        />

                      </li>
                    )
                  )}

                </ul>
              )}

              {state.hasMore && (

                <button
                  type="button"
                  className="sb-cn-load-more"
                  disabled={state.busy}
                  onClick={() => void state.loadMore()}
                >
                  {state.loadingMore
                    ? 'Memuat...'
                    : 'Muat lebih banyak'}
                </button>
              )}

            </>

          )}

        </div>

        <footer className="sb-cn-footer">

          {state.totalCount !== null
            ? `${state.notifications.length} dari ${state.totalCount} notifikasi`
            : 'Notifikasi operasional SmartBin'}

        </footer>

      </section>

    </div>,

    document.body
  );
}
