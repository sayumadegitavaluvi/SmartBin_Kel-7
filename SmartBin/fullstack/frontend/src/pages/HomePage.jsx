import './HomePage.css';

const features = [
  {
    title: 'Dashboard',
    icon: 'dashboard',
    description:
      'Lihat ringkasan kondisi tempat sampah dan hasil analisis.',
  },
  {
    title: 'Monitoring',
    icon: 'monitor',
    description:
      'Pantau kepenuhan dan pembacaan terakhir setiap tong.',
  },
  {
    title: 'Analisis Lokasi',
    icon: 'location',
    description:
      'Temukan lokasi dan kondisi tempat sampah melalui peta.',
  },
  {
    title: 'Lapor Masalah',
    icon: 'report',
    description:
      'Laporkan sampah penuh, berserakan, atau kerusakan.',
  },
];

const guide = [
  {
    title: 'Akses SmartBin',
    description:
      'Buka website SmartBin melalui browser atau pindai QR Code yang tersedia.',
  },
  {
    title: 'Periksa kondisi tempat sampah',
    description:
      'Gunakan menu Monitoring atau Analisis Lokasi untuk mengetahui kondisi dan lokasi tempat sampah.',
  },
  {
    title: 'Kirim laporan jika diperlukan',
    description:
      'Buka Lapor Masalah, pilih tempat sampah dan kategori kendala, isi deskripsi, serta tambahkan foto jika diperlukan.',
  },
  {
    title: 'Lacak status laporan',
    description:
      'Simpan kode pelacakan setelah laporan dikirim. Gunakan kode tersebut pada halaman Lapor Masalah untuk melihat perkembangannya.',
  },
];

function HomeIcon({ name }) {
  const shapes = {
    dashboard: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="3" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="7" height="7" rx="1" />
        <rect x="14" y="14" width="7" height="7" rx="1" />
      </>
    ),
    monitor: (
      <path d="M2 12h5l3-8 4 16 3-8h5" />
    ),
    location: (
      <>
        <path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z" />
        <circle cx="12" cy="10" r="2.5" />
      </>
    ),
    report: (
      <>
        <rect x="5" y="4" width="14" height="18" rx="2" />
        <path d="M9 4V2h6v2M9 10h6M9 14h6M9 18h4" />
      </>
    ),
    sensor: (
      <>
        <rect x="6" y="6" width="12" height="12" rx="2" />
        <rect x="9" y="9" width="6" height="6" rx="1" />
        <path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" />
      </>
    ),
    wifi: (
      <>
        <path d="M3 8a14 14 0 0 1 18 0M6 12a9 9 0 0 1 12 0M9 16a4 4 0 0 1 6 0" />
        <circle cx="12" cy="20" r="0.8" />
      </>
    ),
    screen: (
      <>
        <rect x="2" y="3" width="20" height="14" rx="2" />
        <path d="M12 17v5M7 22h10M6 13l4-4 4 2 4-5" />
      </>
    ),
    arrow: (
      <path d="M4 12h15m-6-6 6 6-6 6" />
    ),
  };

  return (
    <svg
      viewBox="0 0 24 24"
      width="24"
      height="24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {shapes[name]}
    </svg>
  );
}

export default function HomePage({ onNavigate }) {
  function openGuide() {
    const reduceMotion = window.matchMedia(
      '(prefers-reduced-motion: reduce)'
    ).matches;

    document
      .getElementById('sb-home-guide')
      ?.scrollIntoView({
        behavior: reduceMotion ? 'instant' : 'smooth',
        block: 'start',
      });
  }

  function navigateTo(menu) {
    const scrollContainers = [];
    let element = document.querySelector('.sb-home-page');

    while (element) {
      const style = window.getComputedStyle(element);

      if (/auto|scroll|overlay/.test(style.overflowY)) {
        scrollContainers.push(element);
      }

      element = element.parentElement;
    }

    onNavigate(menu);

    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        scrollContainers.forEach((container) => {
          if (container.isConnected) {
            container.scrollTo({
              top: 0,
              behavior: 'instant',
            });
          }
        });

        window.scrollTo({
          top: 0,
          behavior: 'instant',
        });
      });
    });
  }

  return (
    <div className="sb-home-page">

      <section className="sb-home-hero">
        <div className="sb-home-hero-content">
          <span className="sb-home-eyebrow">
            SELAMAT DATANG DI SMARTBIN
          </span>

          <h1>
            Kenali Kondisi Sampah,
            <span> Jaga Lingkungan Bersama.</span>
          </h1>

          <p>
            Akses informasi kondisi tempat sampah,
            temukan lokasinya, dan ikut menjaga
            kebersihan lingkungan melalui pelaporan
            yang mudah.
          </p>

          <div className="sb-home-actions">
            <button
              type="button"
              className="sb-home-button primary"
              onClick={() => navigateTo('Monitoring')}
            >
              Jelajahi SmartBin
              <HomeIcon name="arrow" />
            </button>

            <button
              type="button"
              className="sb-home-button secondary"
              onClick={openGuide}
            >
              Panduan Penggunaan
            </button>
          </div>

          <span className="sb-home-access-note">
            Akses publik tanpa perlu membuat akun.
          </span>
        </div>

        <div className="sb-home-hero-image">
          <img
            src="/smartbin-home-hero.webp"
            alt="Ilustrasi pengguna mengakses informasi SmartBin melalui ponsel."
            width="1440"
            height="867"
            fetchPriority="high"
            decoding="async"
          />
        </div>
      </section>

      <section className="sb-home-section sb-home-about">


        <div>
          <span className="sb-home-eyebrow">
            KENALI SMARTBIN
          </span>

          <h2>Apa itu SmartBin?</h2>

          <p>
            SmartBin adalah sistem informasi berbasis
            Internet of Things (IoT) yang dirancang
            untuk memantau kondisi kepenuhan tempat
            sampah dan membantu pengelolaan
            kebersihan lingkungan.
          </p>

          <p>
            Melalui website ini, masyarakat dapat
            melihat informasi kondisi tempat sampah,
            mengetahui lokasinya, dan menyampaikan
            laporan apabila menemukan masalah.
          </p>
        </div>
      </section>

      <section className="sb-home-section sb-home-process">
        <div className="sb-home-section-heading">
          <span className="sb-home-eyebrow">
            CARA KERJA SISTEM
          </span>
          <h2>Bagaimana SmartBin bekerja?</h2>
          <p>
            Teknologi membantu mengubah pembacaan
            sensor menjadi informasi yang mudah dipahami.
          </p>
        </div>

        <div className="sb-home-process-grid">
          {[
            {
              icon: 'sensor',
              title: 'Pembacaan Sensor',
              text: 'Sensor pada tempat sampah fisik membaca kondisi kepenuhan.',
            },
            {
              icon: 'wifi',
              title: 'Pengiriman Data',
              text: 'Perangkat IoT mengirimkan hasil pembacaan ke sistem penyimpanan data.',
            },
            {
              icon: 'screen',
              title: 'Informasi Monitoring',
              text: 'Website menampilkan data terakhir yang tersedia untuk pengguna.',
            },
          ].map((item, index) => (
            <article
              className="sb-home-process-card"
              key={item.title}
            >
              <div className="sb-home-process-top">
                <div className="sb-home-icon">
                  <HomeIcon name={item.icon} />
                </div>
                <span>0{index + 1}</span>
              </div>
              <h3>{item.title}</h3>
              <p>{item.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="sb-home-section sb-home-features">
        <div className="sb-home-section-heading">
          <span className="sb-home-eyebrow">
            FITUR UTAMA
          </span>
          <h2>Apa yang bisa Anda lakukan?</h2>
          <p>
            Jelajahi fitur publik SmartBin sesuai
            informasi yang Anda perlukan.
          </p>
        </div>

        <div className="sb-home-feature-grid">
          {features.map((feature) => (
            <article
              className="sb-home-feature-card"
              key={feature.title}
            >
              <div className="sb-home-icon">
                <HomeIcon name={feature.icon} />
              </div>

              <h3>{feature.title}</h3>
              <p>{feature.description}</p>

              <button
                type="button"
                className="sb-home-feature-link"
                aria-label={`Buka ${feature.title}`}
                onClick={() => navigateTo(feature.title)}
              >
                Buka fitur
                <HomeIcon name="arrow" />
              </button>
            </article>
          ))}
        </div>
      </section>

      <section
        className="sb-home-section sb-home-guide"
        id="sb-home-guide"
      >
        <div className="sb-home-section-heading">
          <span className="sb-home-eyebrow">
            PANDUAN PENGGUNAAN
          </span>
          <h2>Mudah digunakan oleh siapa saja.</h2>
          <p>
            Ikuti langkah sederhana berikut untuk
            menggunakan SmartBin.
          </p>
        </div>

        <ol className="sb-home-guide-list">
          {guide.map((step, index) => (
            <li key={step.title}>
              <span className="sb-home-step">
                {index + 1}
              </span>

              <div>
                <h3>{step.title}</h3>
                <p>{step.description}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section className="sb-home-section sb-home-data">
        <span className="sb-home-eyebrow">
          INFORMASI SISTEM
        </span>
        <h2>Kenali sumber data SmartBin</h2>

        <div className="sb-home-data-grid">
          <article>
            <span className="sb-home-data-tag physical">
              Data Fisik
            </span>
            <h3>Pembacaan perangkat IoT</h3>
            <p>
              Berasal dari sensor pada perangkat tempat
              sampah fisik yang terdaftar pada sistem.
            </p>
          </article>

          <article>
            <span className="sb-home-data-tag virtual">
              Data Virtual
            </span>
            <h3>Data simulasi pengujian</h3>
            <p>
              Digunakan untuk menguji fitur monitoring
              dan analisis. Bukan pembacaan sensor fisik.
            </p>
          </article>
        </div>


      </section>

      <section className="sb-home-closing">
        <div>
          <span>BERSAMA SMARTBIN</span>
          <h2>
            Lingkungan bersih,
            tanggung jawab bersama.
          </h2>
          <p>
            Kontribusi kecil Anda dapat membantu
            pengelolaan tempat sampah menjadi lebih baik.
          </p>
        </div>

        <button
          type="button"
          className="sb-home-button"
          onClick={() => navigateTo('Lapor Masalah')}
        >
          Laporkan Masalah
          <HomeIcon name="arrow" />
        </button>
      </section>

      <footer className="sb-home-footer">
        <img
          src="/smartbin-logo.webp"
          alt=""
          width="32"
          height="32"
        />
        <div>
          <strong>SmartBin</strong>
          <span>IoT Monitoring System</span>
        </div>
      </footer>

    </div>
  );
}
