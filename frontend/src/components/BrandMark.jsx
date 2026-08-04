export default function BrandMark({ size = 26 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 26 26" aria-hidden="true">
      <rect x="1" y="1" width="24" height="24" rx="7" fill="#0B3D2E" />
      <polyline
        points="6,17 10,11.5 13.5,14 20,7.5"
        fill="none"
        stroke="#2FBF4F"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="20" cy="7.5" r="1.9" fill="#2FBF4F" />
    </svg>
  );
}
