export default function SmartBinUIIcon({ name, size = 23 }) {
  const shapes = {
    recycle: (
      <>
        <path d="m7 7 2.5-4h5L17 7" />
        <path d="m14 5 3 2-3 2" />
        <path d="m17 10 4 6-2.5 4H15" />
        <path d="m17 17-2 3 3 1" />
        <path d="M10 20H5l-2.5-4L5 12" />
        <path d="m6 15-1 4 4-1" />
      </>
    ),
    trash: (
      <>
        <path d="M3 6h18" />
        <path d="M8 6V4h8v2" />
        <path d="M5 6l1 15h12l1-15" />
        <path d="M10 10v7M14 10v7" />
      </>
    ),
    cpu: (
      <>
        <rect x="5" y="5" width="14" height="14" rx="2" />
        <rect x="9" y="9" width="6" height="6" rx="1" />
        <path d="M9 1v4M15 1v4M9 19v4M15 19v4" />
        <path d="M1 9h4M1 15h4M19 9h4M19 15h4" />
      </>
    ),
    monitor: (
      <>
        <rect x="3" y="4" width="18" height="14" rx="2" />
        <path d="M8 22h8M12 18v4" />
        <path d="M7 9h10M7 12h6" />
      </>
    ),
    activity: <path d="M2 12h5l3-7 4 14 3-7h5" />,
    logout: (
      <>
        <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
        <path d="m16 17 5-5-5-5" />
        <path d="M21 12H9" />
      </>
    ),
  };

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {shapes[name] || shapes.activity}
    </svg>
  );
}
