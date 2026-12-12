import './LoginPage.css';
import { useEffect, useRef, useState } from 'react';
import {
  loginInternal,
  getInternalSession,
  getInternalProfile,
} from '../services/authService';
import { isCollectionActor } from '../utils/collectionLifecycle.js';


function getLoginActor(session) {
  const userId = session?.user?.id;

  if (
    !isCollectionActor(userId) ||
    typeof session?.access_token !== 'string' ||
    !session.access_token.trim()
  ) {
    return null;
  }

  return userId.toLowerCase();
}

function matchesLoginProfile(profile, actor) {
  return (
    actor !== null &&
    profile?.authenticated === true &&
    isCollectionActor(profile.user_id) &&
    profile.user_id.toLowerCase() === actor
  );
}


function LoginPage({ onLoginSuccess, onBack }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const submission = useRef({
    active: false,
    busy: false,
    generation: 0,
  });

  useEffect(() => {
    const lifecycle = submission.current;

    lifecycle.active = true;
    lifecycle.busy = false;
    lifecycle.generation += 1;

    return () => {
      lifecycle.active = false;
      lifecycle.busy = false;
      lifecycle.generation += 1;
    };
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();

    const lifecycle = submission.current;

    if (
      loading ||
      lifecycle.busy ||
      !lifecycle.active
    ) {
      return;
    }

    lifecycle.busy = true;

    const generation = ++lifecycle.generation;

    function isCurrent() {
      return (
        lifecycle.active &&
        lifecycle.generation === generation
      );
    }

    setError('');
    setLoading(true);

    try {
      const cleanEmail = email.trim();

      if (!cleanEmail || !password) {
        throw new Error(
          'Email dan password wajib diisi.'
        );
      }

      const loginResult = await loginInternal(
        cleanEmail,
        password
      );

      if (!isCurrent()) return;

      const actor = getLoginActor(
        loginResult?.session
      );

      if (!actor) {
        throw new Error(
          'Sesi login tidak dapat diverifikasi. Silakan coba kembali.'
        );
      }

      const before = await getInternalSession();

      if (!isCurrent()) return;

      if (getLoginActor(before) !== actor) {
        throw new Error(
          'Sesi pengguna telah berubah. Silakan masuk kembali.'
        );
      }

      const profile = await getInternalProfile();

      if (!isCurrent()) return;

      const after = await getInternalSession();

      if (!isCurrent()) return;

      if (
        getLoginActor(after) !== actor ||
        !matchesLoginProfile(profile, actor)
      ) {
        throw new Error(
          'Identitas akun tidak dapat diverifikasi. Silakan masuk kembali.'
        );
      }

      if (typeof onLoginSuccess !== 'function') {
        throw new Error(
          'Proses masuk belum dapat diselesaikan. Silakan coba kembali.'
        );
      }

      const accepted = await onLoginSuccess(
        profile
      );

      if (!isCurrent()) return;

      if (accepted !== true) {
        throw new Error(
          'Verifikasi sesi belum berhasil. Silakan masuk kembali.'
        );
      }

      setPassword('');

    } catch (err) {

      if (!isCurrent()) return;

      // Do not automatically sign out on login failure.
      // The current session may belong to another operation
      // or a different account.

      setError(
        err instanceof Error && err.message
          ? err.message
          : 'Login gagal. Silakan periksa kembali akun Anda.'
      );

    } finally {

      if (isCurrent()) {
        lifecycle.busy = false;
        setLoading(false);
      }
    }
  }

  return (
    <main className="smartbin-login-page">
      <section className="smartbin-login-card">
        <div className="smartbin-login-heading">
          <span className="smartbin-login-brand">
            SmartBin
          </span>

          <h1>Login Pengguna Internal</h1>

          <p>
            Masuk menggunakan akun yang terdaftar
            pada sistem SmartBin.
          </p>
        </div>

        <form onSubmit={handleSubmit}>
          <label htmlFor="login-email">
            Email
          </label>

          <input
            id="login-email"
            type="email"
            autoComplete="username"
            value={email}
            onChange={(event) =>
              setEmail(event.target.value)
            }
            placeholder="Masukkan email"
            required
            disabled={loading}
          />

          <label htmlFor="login-password">
            Password
          </label>

          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) =>
              setPassword(event.target.value)
            }
            placeholder="Masukkan password"
            required
            disabled={loading}
          />

          {error && (
            <p role="alert" className="smartbin-login-error">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={loading}
            aria-busy={loading}
          >
            {loading ? (
              <span className="smartbin-login-loading">
                <span
                  className="smartbin-login-spinner"
                  aria-hidden="true"
                />
                Memverifikasi akun...
              </span>
            ) : (
              'Masuk'
            )}
          </button>
        </form>

        <button
          type="button"
          onClick={onBack}
          disabled={loading}
          className="smartbin-login-back"
        >
          Kembali ke Home
        </button>
      </section>
    </main>
  );
}

export default LoginPage;
