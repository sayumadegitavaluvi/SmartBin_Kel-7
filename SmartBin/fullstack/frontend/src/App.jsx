import { useEffect, useRef, useState } from 'react';
import Dashboard from './pages/Dashboard';
import LoginPage from './pages/LoginPage';
import AuthToast from './components/AuthToast';
import LogoutConfirm from './components/LogoutConfirm';
import {
  getInternalSession,
  getInternalProfile,
  logoutInternal,
  subscribeAuthChanges,
} from './services/authService';
import { isCollectionActor } from './utils/collectionLifecycle.js';
import './App.css';
import './smartbin-theme.css';
import './smartbin-mobile.css';
import './smartbin-desktop.css';
import './collection-notifications.css';

function getCurrentPage() {
  return window.location.hash;
}


function normalizeSessionActor(value) {
  return isCollectionActor(value)
    ? value.toLowerCase()
    : null;
}

function getSessionActor(session) {
  if (
    typeof session?.access_token !== 'string' ||
    !session.access_token.trim()
  ) {
    return null;
  }

  return normalizeSessionActor(session.user?.id);
}

function isMatchingProfile(profile, actor) {
  return (
    actor !== null &&
    profile?.authenticated === true &&
    normalizeSessionActor(profile.user_id) === actor
  );
}


function App() {
  const [page, setPage] = useState(getCurrentPage);
  const [profile, setProfile] = useState(null);
  const [sessionReady, setSessionReady] = useState(false);
  const [toast, setToast] = useState(null);
  const [logoutOpen, setLogoutOpen] = useState(false);
  const [logoutLoading, setLogoutLoading] = useState(false);

  const sessionLifecycle = useRef({
    active: false,
    actor: null,
    generation: 0,
    profile: null,
  });

  useEffect(() => {
    function handleHashChange() {
      setPage(getCurrentPage());
    }

    window.addEventListener('hashchange', handleHashChange);

    return () => {
      window.removeEventListener(
        'hashchange',
        handleHashChange
      );
    };
  }, []);

  useEffect(() => {
    const lifecycle = sessionLifecycle.current;

    lifecycle.active = true;
    lifecycle.actor = null;
    lifecycle.profile = null;
    lifecycle.generation += 1;

    let effectActive = true;
    let profileTimer = null;
    let unsubscribe = null;
    let profilePending = false;

    function clearProfileTimer() {
      if (profileTimer !== null) {
        window.clearTimeout(profileTimer);
        profileTimer = null;
      }
    }

    function isCurrent(generation, actor) {
      return (
        effectActive &&
        lifecycle.active &&
        lifecycle.generation === generation &&
        lifecycle.actor === actor
      );
    }

    function clearProfile() {
      lifecycle.profile = null;

      setProfile(null);
      setLogoutOpen(false);
      setToast(null);
    }

    async function restoreProfile(actor, generation) {
      try {
        if (!isCurrent(generation, actor)) return;

        const before = await getInternalSession();

        if (!isCurrent(generation, actor)) return;

        if (getSessionActor(before) !== actor) {
          throw new Error('Identitas session telah berubah.');
        }

        const userProfile = await getInternalProfile();

        if (!isCurrent(generation, actor)) return;

        const after = await getInternalSession();

        if (!isCurrent(generation, actor)) return;

        if (
          getSessionActor(after) !== actor ||
          !isMatchingProfile(userProfile, actor)
        ) {
          throw new Error('Identitas profil tidak sesuai.');
        }

        lifecycle.profile = userProfile;

        setProfile(userProfile);

      } catch {
        if (isCurrent(generation, actor)) {
          clearProfile();
        }
      } finally {
        if (isCurrent(generation, actor)) {
          profilePending = false;
          setSessionReady(true);
        }
      }
    }

    function scheduleProfile(actor, generation) {
      clearProfileTimer();

      profilePending = true;

      profileTimer = window.setTimeout(() => {
        profileTimer = null;

        if (!isCurrent(generation, actor)) return;

        // LoginPage handles explicit interactive login.
        // Do not interrupt its profile handoff.

        if (
          window.location.hash === '#login' &&
          !lifecycle.profile
        ) {
          profilePending = false;

          setSessionReady(true);
          return;
        }

        void restoreProfile(actor, generation);

      }, 0);
    }

    function applySession(session) {
      if (!effectActive || !lifecycle.active) return;

      const actor = getSessionActor(session);

      if (!actor) {
        clearProfileTimer();

        profilePending = false;

        lifecycle.generation += 1;
        lifecycle.actor = null;

        clearProfile();

        setSessionReady(true);
        return;
      }

      if (lifecycle.actor === actor) {

        // Preserve the verified profile during token refresh.
        // Permit recovery if profile verification previously failed.

        if (
          !lifecycle.profile &&
          !profilePending &&
          window.location.hash !== '#login'
        ) {
          scheduleProfile(
            actor,
            lifecycle.generation
          );
        }

        return;
      }

      clearProfileTimer();

      profilePending = false;

      lifecycle.generation += 1;
      lifecycle.actor = actor;

      clearProfile();

      // Profile requests are scheduled outside the auth callback.

      scheduleProfile(
        actor,
        lifecycle.generation
      );
    }

    const initialGeneration = lifecycle.generation;

    try {
      unsubscribe = subscribeAuthChanges(
        (event, session) => {

          applySession(
            event === 'SIGNED_OUT' ? null : session
          );
        }
      );

    } catch {
      clearProfileTimer();

      profilePending = false;

      lifecycle.generation += 1;
      lifecycle.actor = null;

      const failedGeneration = lifecycle.generation;

      // Handle subscription failure asynchronously.
      // Do not call React state setters directly in the effect.

      profileTimer = window.setTimeout(() => {
        profileTimer = null;

        if (!isCurrent(failedGeneration, null)) {
          return;
        }

        clearProfile();
        setSessionReady(true);

      }, 0);
    }

    async function restoreSession() {
      try {
        const session = await getInternalSession();

        if (
          effectActive &&
          lifecycle.generation === initialGeneration
        ) {
          applySession(session);
        }

      } catch {
        if (
          effectActive &&
          lifecycle.generation === initialGeneration
        ) {
          applySession(null);
        }
      }
    }

    if (typeof unsubscribe === 'function') {
      void restoreSession();
    }

    return () => {
      effectActive = false;

      lifecycle.active = false;
      lifecycle.generation += 1;

      profilePending = false;

      clearProfileTimer();

      if (typeof unsubscribe === 'function') {
        unsubscribe();
      }
    };
  }, []);

  async function handleLoginSuccess(userProfile) {
    const lifecycle = sessionLifecycle.current;

    const generation = lifecycle.generation;

    try {
      const session = await getInternalSession();

      const actor = getSessionActor(session);

      if (
        !lifecycle.active ||
        lifecycle.generation !== generation
      ) {
        return false;
      }

      if (
        !isMatchingProfile(userProfile, actor) ||
        lifecycle.actor !== actor
      ) {
        return false;
      }

      lifecycle.generation += 1;
      lifecycle.profile = userProfile;

    } catch {
      return false;
    }

    setProfile(userProfile);
    setSessionReady(true);
    setToast({
      title: 'Login Berhasil',
      message: 'Selamat datang di SmartBin. Akun Anda berhasil diverifikasi.',
      type: 'success',
    });
    window.location.hash = '#dashboard';
    setPage('#dashboard');

    return true;
  }

  function handleOpenLogin() {
    window.location.hash = '#login';
    setPage('#login');
  }

  function handleLogout() {
    setToast(null);
    setLogoutOpen(true);
  }

  function handleCancelLogout() {
    if (logoutLoading) return;
    setLogoutOpen(false);
  }

  async function handleConfirmLogout() {
    if (logoutLoading) return;

    const lifecycle = sessionLifecycle.current;

    const logoutActor = lifecycle.actor;

    setLogoutLoading(true);

    try {
      await logoutInternal();

      if (!lifecycle.active) return;

      if (
        lifecycle.actor !== null &&
        lifecycle.actor !== logoutActor
      ) {
        return;
      }

      const generation = lifecycle.generation;

      const currentSession = await getInternalSession();

      if (
        !lifecycle.active ||
        lifecycle.generation !== generation ||
        getSessionActor(currentSession) !== null
      ) {
        return;
      }

      lifecycle.generation += 1;
      lifecycle.actor = null;
      lifecycle.profile = null;

      setProfile(null);
      setLogoutOpen(false);

      window.location.hash = '#home';
      setPage('#home');

      setToast({
        title: 'Logout Berhasil',
        message: 'Anda telah keluar dari akun SmartBin dan kembali sebagai Pengunjung.',
        type: 'success',
      });
    } catch (error) {
      if (
        !lifecycle.active ||
        (
          lifecycle.actor !== null &&
          lifecycle.actor !== logoutActor
        )
      ) {
        return;
      }

      setToast({
        title: 'Logout Gagal',
        message: error.message || 'Gagal keluar dari akun. Silakan coba kembali.',
        type: 'error',
      });
    } finally {
      if (lifecycle.active) {
        setLogoutLoading(false);
      }
    }
  }

  function handleBack() {
    window.location.hash = '#home';
    setPage('#home');
  }

  if (!sessionReady) {
    return (
      <main
        role="status"
        aria-live="polite"
        style={{
          minHeight: '100svh',
          display: 'grid',
          placeItems: 'center',
          background: '#f1f7f3',
          color: '#176646',
        }}
      >
        Memuat SmartBin...
      </main>
    );
  }

  if (page === '#login' && !profile) {
    return (
      <LoginPage
        onLoginSuccess={handleLoginSuccess}
        onBack={handleBack}
      />
    );
  }

  return (
    <>
      <Dashboard
        key={profile
          ? `${normalizeSessionActor(profile.user_id)}:${profile.internal_role}`
          : 'public'}
        route={page}
        profile={profile}
        onLogin={handleOpenLogin}
        onLogout={handleLogout}
      />
      <LogoutConfirm
        open={logoutOpen}
        loading={logoutLoading}
        onCancel={handleCancelLogout}
        onConfirm={handleConfirmLogout}
      />
      {toast && (
        <AuthToast
          title={toast.title}
          message={toast.message}
          type={toast.type}
          onClose={() => setToast(null)}
        />
      )}
    </>
  );
}

export default App;
