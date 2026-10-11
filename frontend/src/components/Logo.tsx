// The mark is a geometric "C" whose lower terminal becomes a plus sign —
// coverage + care. It uses currentColor so it inherits the surrounding
// text color in both themes.
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="3 3 42 42"
      aria-hidden="true"
      focusable="false"
    >
      <path
        d="M33.61 13.39A15 15 0 1 0 29.10 37.70"
        fill="none"
        stroke="currentColor"
        strokeWidth="6"
      />
      <rect x="27.29" y="29.6" width="16" height="6" fill="currentColor" />
      <rect x="32.29" y="24.6" width="6" height="16" fill="currentColor" />
    </svg>
  );
}

export function Wordmark() {
  return (
    <span className="wordmark">
      <span className="wordmarkCoverage">Coverage</span>{" "}
      <em className="wordmarkAgent">Agent</em>
    </span>
  );
}
