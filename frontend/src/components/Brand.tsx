/** Measured history (solid line) opening into a forecast range (cone). */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <path d="M15 17 30 4v18z" fill="#e0a030" opacity=".4" />
      <path
        d="M2 25l6-4 3.5 1.5L15 17"
        fill="none"
        stroke="#fff"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M15 17 29 12.5" stroke="#e0a030" strokeWidth="2.5" strokeLinecap="round" />
    </svg>
  );
}
