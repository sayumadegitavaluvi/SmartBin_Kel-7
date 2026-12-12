import CollectionNotificationBell from '../components/CollectionNotificationBell.jsx';
import SidebarMenuIcon from '../components/SidebarMenuIcon';
import SmartBinUIIcon from '../components/SmartBinUIIcon';
import ClusteringPanel from '../components/ClusteringPanel';
import PublicClusteringSection from '../components/PublicClusteringSection';
import MonitoringPage from './MonitoringPage';
import HomePage from './HomePage';
import HistoryPage from './HistoryPage';
import CollectionHistory from '../components/CollectionHistory.jsx';
import ReportPage from './ReportPage';
import CitizenReportPage from './CitizenReportPage';
import InternalReportPage from './InternalReportPage';
import LocationAnalysisPage from './LocationAnalysisPage';
import { useEffect, useState } from 'react';
import { getAllLatestBinsMonitoring } from '../services/monitoringService';
import { getMonitoringFreshness } from '../utils/monitoringFreshness';

const menuItems = [
  { icon: 'home', label: 'Home' },
  { icon: '▦', label: 'Dashboard' },
  { icon: '▤', label: 'Monitoring' },
  { icon: '▥', label: 'Riwayat Data' },
  { icon: '▥', label: 'Riwayat Pengangkutan' },
  { icon: '⌖', label: 'Analisis Lokasi' },
  { icon: '▧', label: 'Laporan Monitoring' },
  { icon: '!', label: 'Lapor Masalah' },
];

function formatPercent(value) {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return '—';
  }

  return `${new Intl.NumberFormat('id-ID', {
    maximumFractionDigits: 2,
  }).format(value)}%`;
}

function formatTime(value) {
  if (!value) return 'Belum ada pembacaan';

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return 'Waktu tidak valid';
  }

  return `${date.toLocaleString('id-ID', {
    timeZone: 'Asia/Jakarta',
    dateStyle: 'medium',
    timeStyle: 'short',
  })} WIB`;
}

const menuRoutes = {
  Home: '#home',
  Dashboard: '#dashboard',
  Monitoring: '#monitoring',
  'Analisis Lokasi': '#lokasi',
  'Lapor Masalah': '#lapor',
  'Riwayat Data': '#riwayat',
  'Riwayat Pengangkutan': '#riwayat-pengangkutan',
  'Laporan Monitoring': '#laporan-monitoring',
  'Penanganan Laporan': '#penanganan',
};

function Dashboard({ route, profile, onLogin, onLogout }) {

  const canHandleReports = [
    'admin', 'petugas', 'pengelola'
  ].includes(profile?.internal_role);

  const role = profile?.internal_role;
  const canRunAiTesting = role === 'admin';

  const roleMenus = {
    admin: [
      'Dashboard',
      'Monitoring',
      'Riwayat Data',
      'Riwayat Pengangkutan',
      'Analisis Lokasi',
      'Laporan Monitoring',
    ],
    petugas: [
      'Dashboard',
      'Monitoring',
      'Riwayat Pengangkutan',
      'Analisis Lokasi',
    ],
    pengelola: [
      'Dashboard',
      'Monitoring',
      'Riwayat Data',
      'Riwayat Pengangkutan',
      'Analisis Lokasi',
      'Laporan Monitoring',
    ],
    publik: [
      'Home',
      'Dashboard',
      'Monitoring',
      'Analisis Lokasi',
      'Lapor Masalah',
    ],
  };

  const allowedMenus = roleMenus[role] || roleMenus.publik;

  const visibleMenuItems = [
    ...menuItems.filter(item =>
      allowedMenus.includes(item.label)
    ),
    ...(canHandleReports
      ? [{ icon: '✓', label: 'Penanganan Laporan' }]
      : []),
  ];

  const defaultMenu = canHandleReports
    ? 'Dashboard'
    : 'Home';

  const requestedMenu = Object.keys(menuRoutes).find(
    menu => menuRoutes[menu] === route
  );

  const activeMenu = visibleMenuItems.some(
    item => item.label === requestedMenu
  ) ? requestedMenu : defaultMenu;

  const activeRoute = menuRoutes[activeMenu];

  function setActiveMenu(menu) {
    if (!visibleMenuItems.some(item => item.label === menu)) {
      return;
    }

    const nextRoute = menuRoutes[menu];

    if (nextRoute && window.location.hash !== nextRoute) {
      window.location.assign(nextRoute);
    }
  }

  useEffect(() => {
    if (
      window.location.hash === route
      && route !== activeRoute
    ) {
      const nextUrl = new URL(window.location.href);

      nextUrl.hash = activeRoute;

      window.history.replaceState(
        window.history.state,
        '',
        nextUrl
      );

      window.dispatchEvent(
        new HashChangeEvent('hashchange')
      );
    }
  }, [route, activeRoute]);

  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      let element = document.querySelector(
        '.dashboard-content'
      );

      while (element) {
        const style = window.getComputedStyle(element);

        if (/auto|scroll|overlay/.test(style.overflowY)) {
          element.scrollTo({
            top: 0,
            behavior: 'instant',
          });
        }

        element = element.parentElement;
      }

      window.scrollTo({
        top: 0,
        behavior: 'instant',
      });
    });

    return () => cancelAnimationFrame(frame);
  }, [activeMenu]);

  const [showAllBins, setShowAllBins] = useState(false);
  const [showAiTesting, setShowAiTesting] = useState(false);

  const [previousCanRunAiTesting, setPreviousCanRunAiTesting] =
    useState(canRunAiTesting);

  if (previousCanRunAiTesting !== canRunAiTesting) {
    setPreviousCanRunAiTesting(canRunAiTesting);

    if (!canRunAiTesting) {
      setShowAiTesting(false);
    }
  }

  const [bins, setBins] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const controller = new AbortController();

    async function loadMonitoring() {
      try {
        const results = await getAllLatestBinsMonitoring(
          controller.signal
        );

        if (!controller.signal.aborted) {
          setBins(results);
          setError('');
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err.message || 'Gagal mengambil data monitoring.');
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadMonitoring();

    // Memeriksa pembaruan data setiap 60 detik.
    const intervalId = setInterval(loadMonitoring, 60000);
    const freshnessTimerId = setInterval(() => {
      setNowMs(Date.now());
    }, 60000);

    return () => {
      controller.abort();
      clearInterval(intervalId);
      clearInterval(freshnessTimerId);
    };
  }, []);

  const totalFisik = bins.filter(
    (bin) => bin.jenis_tong === 'fisik'
  ).length;

  const totalVirtual = bins.filter(
    (bin) => bin.jenis_tong === 'virtual'
  ).length;

  const totalMonitoring = bins.filter(
    (bin) => bin.monitoring !== null
  ).length;

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <img
              className="sb-brand-logo"
              src="/smartbin-logo.webp"
              alt=""
              width={42}
              height={42}
            />
          </div>
          <div>
            <h2>SmartBin</h2>
            <span>IoT Monitoring System</span>
          </div>
        </div>

        <div className="sidebar-label">MENU UTAMA</div>

        <nav className="sidebar-nav" aria-label="Navigasi utama">
          {visibleMenuItems.map((item) => (
            <button
              key={item.label}
              type="button"
              className={`nav-item ${
                activeMenu === item.label ? 'active' : ''
              }`}
              onClick={() => setActiveMenu(item.label)}
            >
              <span className="nav-icon">{item.label === 'Home' ? (
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z" />
                  <path d="M9 21v-8h6v8" />
                </svg>
              ) : (
                <SidebarMenuIcon name={item.label} />
              )}</span>
              {item.label}
            </button>
          ))}
        </nav>

      </aside>

      <nav
        className="mobile-bottom-nav"
        aria-label="Navigasi utama mobile"
        style={{
          gridTemplateColumns:
            `repeat(${visibleMenuItems.length}, minmax(0, 1fr))`,
        }}
      >
        {visibleMenuItems.map((item) => {
          const shortLabels = {
            Home: 'Home',
            Dashboard: profile ? 'Beranda' : 'Dashboard',
            Monitoring: 'Monitor',
            'Riwayat Data': 'Riwayat',
            'Riwayat Pengangkutan': 'Angkut',
            'Analisis Lokasi': 'Lokasi',
            'Laporan Monitoring': 'Laporan',
            'Lapor Masalah': 'Lapor',
            'Penanganan Laporan': 'Tangani',
          };

          return (
            <button
              key={item.label}
              type="button"
              title={item.label}
              aria-label={item.label}
              aria-current={activeMenu === item.label ? 'page' : undefined}
              className={`mobile-nav-item ${
                activeMenu === item.label ? 'active' : ''
              }`}
              onClick={() => setActiveMenu(item.label)}
            >
              <span className="mobile-nav-icon">
                {item.label === 'Home' ? (
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z" />
                  <path d="M9 21v-8h6v8" />
                </svg>
              ) : (
                <SidebarMenuIcon name={item.label} />
              )}
              </span>
              <span className="mobile-nav-label">
                {shortLabels[item.label] || item.label}
              </span>
            </button>
          );
        })}
      </nav>

      <div className="main-area">
        <div className="topbar">
          <span className="sb-desktop-breadcrumb">
            SmartBin / {activeMenu}
          </span>

          <div className="sb-mobile-brand">
            <img
              src="/smartbin-logo.webp"
              alt=""
              width={32}
              height={32}
            />

            <div className="sb-mobile-brand-text">
              <strong>SmartBin</strong>
              <small>{activeMenu}</small>
            </div>
          </div>

          <div className="admin-profile">
              <CollectionNotificationBell
                userId={profile?.user_id}
                role={profile?.internal_role}
              />
              <span className="admin-avatar">
                {profile?.internal_role === 'admin'
                    ? 'A'
                    : profile?.internal_role === 'petugas'
                      ? 'P'
                      : profile?.internal_role === 'pengelola'
                        ? 'G'
                        : profile
                          ? 'I'
                          : 'P'}
              </span>

              <span>
                {profile?.internal_role === 'admin'
                    ? 'Admin SmartBin'
                    : profile?.internal_role === 'petugas'
                      ? 'Petugas SmartBin'
                      : profile?.internal_role === 'pengelola'
                        ? 'Pengelola SmartBin'
                        : profile
                          ? 'Pengguna Tanpa Role'
                          : 'Pengunjung'}
              </span>

              {profile ? (
                <button
                  type="button"
                  className="auth-header-button sb-logout-icon-button"
                  onClick={onLogout}
                title="Keluar dari akun"
                    aria-label="Logout dari SmartBin"
                  >
                    <SmartBinUIIcon name="logout" size={20} />
                  </button>
              ) : (
                <button
                  type="button"
                  className="auth-header-button"
                  onClick={onLogin}
                >
                  Login
                </button>
              )}
            </div>
        </div>

        <main className="dashboard-content">
          {activeMenu === 'Home' ? (
            <HomePage onNavigate={setActiveMenu} />
          ) : activeMenu === 'Dashboard' ? (
            <>
          <div className="page-heading">
            <div>
              <span className="eyebrow">OVERVIEW SISTEM</span>
              <h1>Dashboard SmartBin</h1>
              <p>
                Sistem Monitoring Kondisi Tempat Sampah Berbasis IoT
              </p>
            </div>
            <span className="demo-badge">Mode Pratinjau</span>
          </div>

          <div className="stats-grid">
            <div className="stat-card">
              <div className="stat-icon green"><SmartBinUIIcon name="trash" /></div>
              <span className="stat-label">Total Tong</span>
              <strong>{loading ? '...' : bins.length}</strong>
              <small>Unit terdaftar di database</small>
            </div>

            <div className="stat-card">
              <div className="stat-icon green-light"><SmartBinUIIcon name="cpu" /></div>
              <span className="stat-label">Tong Fisik</span>
              <strong>{loading ? '...' : totalFisik}</strong>
              <small>Perangkat monitoring fisik</small>
            </div>

            <div className="stat-card">
              <div className="stat-icon orange"><SmartBinUIIcon name="monitor" /></div>
              <span className="stat-label">Tong Virtual</span>
              <strong>{loading ? '...' : totalVirtual}</strong>
              <small>Titik monitoring simulasi</small>
            </div>

            <div className="stat-card">
              <div className="stat-icon yellow"><SmartBinUIIcon name="activity" /></div>
              <span className="stat-label">Data Monitoring</span>
              <strong>{loading ? '...' : totalMonitoring}</strong>
              <small>Tong yang memiliki pembacaan</small>
            </div>
          </div>

          <div className="smartbin-dashboard-stack">
            <section className="panel monitoring-panel">
              <div className="panel-heading">
                <div>
                  <h2>Kondisi Tong Sampah</h2>
                  <p>Pembacaan kepenuhan terakhir setiap tong</p>
                </div>
                <div className="monitoring-actions">
                  <span className="panel-tag">
                    Fisik & Simulasi
                  </span>
                  {bins.length > 5 && (
                    <button
                      type="button"
                      className="monitoring-toggle"
                      onClick={() => setShowAllBins((value) => !value)}
                      aria-expanded={showAllBins}
                    >
                      {showAllBins
                        ? 'Tampilkan ringkasan'
                        : 'Lihat semua monitoring'}
                    </button>
                  )}
                </div>
              </div>

              {error && (
                <p className="panel-note" role="alert">
                  Koneksi API bermasalah: {error}
                </p>
              )}

              {loading && (
                <p className="panel-note">
                  Mengambil data monitoring dari Django...
                </p>
              )}

              {!loading && bins.length === 0 && (
                <p className="panel-note">
                  Belum ada data tong yang tersedia.
                </p>
              )}

              <div className="bin-grid">
                {(showAllBins ? bins : bins.slice(0, 5)).map((bin) => {
                  const fullness =
                    bin.monitoring?.tingkat_kepenuhan;

                  const hasReading =
                    typeof fullness === 'number' &&
                    Number.isFinite(fullness);

                  const progress = hasReading
                    ? Math.min(100, Math.max(0, fullness))
                    : 0;

                  const freshness = getMonitoringFreshness(
                    bin,
                    nowMs
                  );

                  return (
                    <div className="bin-card" key={bin.id_tong}>
                      <strong>{bin.kode_tong}</strong>

                      <div
                        className="progress-ring"
                        style={{
                          '--progress': `${progress}%`,
                        }}
                        role="progressbar"
                        aria-label={`Kepenuhan ${bin.kode_tong}`}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={
                          hasReading ? progress : undefined
                        }
                      >
                        <span>
                          {formatPercent(fullness)}
                        </span>
                      </div>

                      <span className="bin-status">
                        {bin.jenis_tong === 'fisik'
                          ? 'Fisik · ESP32'
                          : 'Virtual · Simulasi'}
                      </span>

                      <small>
                        {bin.lokasi?.nama_lokasi ??
                          'Lokasi belum tersedia'}
                      </small>

                      <small>
                        {formatTime(
                          bin.monitoring?.waktu_pembacaan
                        )}
                      </small>

                      <div className="freshness-info">
                        <span className={`freshness-badge ${freshness.type}`}>
                          {freshness.label}
                        </span>
                        <small>{freshness.description}</small>
                      </div>
                    </div>
                  );
                })}
              </div>

              <p className="panel-note">
                Data diambil dari Django REST API dan diperiksa
                kembali setiap 60 detik. Pembacaan simulasi
                bukan hasil sensor fisik.
              </p>
            </section>

            <div className="ai-slot">
  <PublicClusteringSection />
</div>



<div className="daily-admin-section">
{canRunAiTesting && (
                  <>
                    <section className="ai-teaser">
                  <span className="ai-teaser-label">
                    MODE PENGUJIAN
                  </span>

                  <div className="ai-teaser-symbol" aria-hidden="true">
                    <span>✦</span>
                    <span>▥</span>
                    <span>⌁</span>
                  </div>

                  <h2>Analisis AI Clustering</h2>
                  <p>
                    Pengelompokan pola kepenuhan menggunakan
                    model AI berdasarkan histori sensor.
                  </p>

                  <div className="ai-teaser-status">
                    Hasil operasional belum tervalidasi
                  </div>

                  <button
                    type="button"
                    className="ai-teaser-button"
                    onClick={() => setShowAiTesting((value) => !value)}
                    aria-expanded={showAiTesting}
                  >
                    {showAiTesting
                      ? 'Tutup Pengelolaan AI'
                      : 'Kelola Analisis AI'}
                  </button>
                </section>

                {showAiTesting && <ClusteringPanel />}
                  </>
                )}
</div>
            </div>
                      </>
          ) : activeMenu === 'Penanganan Laporan' ? (

            canHandleReports ? (
              <InternalReportPage
                key={profile.internal_role}
                profile={profile}
                bins={bins}
              />
            ) : (
              <section className="panel">
                <h2>Akses Internal</h2>
                <p>Silakan login sebagai pengguna internal.</p>
              </section>
            )

          ) : activeMenu === 'Lapor Masalah' ? (
            <CitizenReportPage bins={bins} />
          ) : activeMenu === 'Laporan Monitoring' ? (
            <ReportPage
              bins={bins}
              loading={loading}
              error={error}
              nowMs={nowMs}
            />
          ) : activeMenu === 'Riwayat Pengangkutan' ? (

            <CollectionHistory
              role={role}
              userId={profile?.user_id}
            />

          ) : activeMenu === 'Riwayat Data' ? (
            <HistoryPage bins={bins} />
          ) : activeMenu === 'Monitoring' ? (
            <MonitoringPage
              bins={bins}
              loading={loading}
              error={error}
              nowMs={nowMs}
              role={role}
              userId={profile?.user_id}
            />
          ) : activeMenu === 'Analisis Lokasi' ? (
            <LocationAnalysisPage
              bins={bins}
              loading={loading}
              error={error}
              nowMs={nowMs}
            />
          ) : (
            <section className="m-page">
              <header className="m-page-hero">
                <div>
                  <span className="m-page-eyebrow">
                    SMARTBIN · PENGEMBANGAN
                  </span>
                  <h1>{activeMenu}</h1>
                  <p>
                    Halaman ini sedang disiapkan sesuai kebutuhan
                    sistem dan pembagian hak akses SmartBin.
                  </p>
                </div>
              </header>
            </section>
          )}
        </main>
      </div>
    </div>
  );
}

export default Dashboard;
