function SidebarMenuIcon({ name }) {
  const icons = {
    Dashboard: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1.5" />
        <rect x="14" y="3" width="7" height="7" rx="1.5" />
        <rect x="3" y="14" width="7" height="7" rx="1.5" />
        <rect x="14" y="14" width="7" height="7" rx="1.5" />
      </>
    ),

    Monitoring: (
      <path d="M3 13h4l3-8 4 14 3-6h4" />
    ),

    'Riwayat Data': (
      <>
        <path d="M3 11a9 9 0 1 1 2.64 6.36" />
        <path d="M3 3v8h8" />
        <path d="M12 7v5l3 2" />
      </>
    ),

    'Riwayat Pengangkutan': (
      <>
        <rect x="3" y="5" width="12" height="11" rx="1.5" />
        <path d="M15 9h4l3 4v3h-7" />
        <circle cx="7.5" cy="18" r="2" />
        <circle cx="18.5" cy="18" r="2" />
        <path d="M9.5 18h7" />
      </>
    ),

    'Analisis Lokasi': (
      <>
        <path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z" />
        <circle cx="12" cy="10" r="2.5" />
      </>
    ),

    'Lapor Masalah': (
      <>
        <path d="M12 9v4" />
        <path d="M12 17h.01" />
        <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z" />
      </>
    ),

    'Penanganan Laporan': (
      <>
        <rect x="5" y="4" width="14" height="18" rx="2" />
        <rect x="9" y="2" width="6" height="4" rx="1" />
        <path d="m8 13 2.5 2.5L16 10" />
        <path d="M8 19h8" />
      </>
    ),

    'Laporan Monitoring': (
      <>
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" />
        <path d="M14 2v6h6" />
        <path d="M8 13h8" />
        <path d="M8 17h6" />
      </>
    ),
  };

  return (
    <svg
      viewBox="0 0 24 24"
      width="22"
      height="22"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {icons[name] ?? icons.Dashboard}
    </svg>
  );
}

export default SidebarMenuIcon;
