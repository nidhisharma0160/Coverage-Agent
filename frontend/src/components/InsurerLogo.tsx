import { useId } from "react";
import type { InsurerIdentity } from "@/lib/insurers";

// Logo marks for the fictional demo carriers. Deliberately generic shapes
// in colors away from Coverage Agent's blue, so they read as separate
// companies without resembling any real carrier's branding. Decorative:
// the carrier's name is always shown as text next to it.
export function InsurerLogo({
  insurer,
  className,
}: {
  insurer: InsurerIdentity;
  className?: string;
}) {
  const gradientId = useId();

  if (insurer.mark === "harborview") {
    return (
      <svg className={className} viewBox="0 0 48 48" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#2fa597" />
            <stop offset="1" stopColor="#0e5a6b" />
          </linearGradient>
        </defs>
        <path
          d="M24 4.5 39.5 10v13.5c0 9.6-6.4 17.3-15.5 20-9.1-2.7-15.5-10.4-15.5-20V10Z"
          fill={`url(#${gradientId})`}
        />
        <path
          d="M15.5 16.5h17M24 16.5v17"
          stroke="#ffffff"
          strokeWidth="4.2"
          strokeLinecap="round"
          fill="none"
        />
      </svg>
    );
  }

  if (insurer.mark === "northbay") {
    return (
      <svg className={className} viewBox="0 0 48 48" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#f08a5d" />
            <stop offset="1" stopColor="#b94a35" />
          </linearGradient>
        </defs>
        <rect x="5" y="5" width="38" height="38" rx="12" fill={`url(#${gradientId})`} />
        {/* Serif "N" in the site's Playfair Display, matching the
            monogram it replaced. */}
        <text
          x="24"
          y="33.5"
          textAnchor="middle"
          fill="#ffffff"
          // A style prop, not the fontFamily attribute: CSS variables only
          // resolve in style, not in SVG presentation attributes.
          style={{ fontFamily: "var(--font-playfair), Georgia, serif" }}
          fontWeight="600"
          fontSize="27"
        >
          N
        </text>
      </svg>
    );
  }

  // Any other carrier: a neutral monogram badge.
  return (
    <span className={`insurerMonogram ${className ?? ""}`} aria-hidden="true">
      {insurer.monogram}
    </span>
  );
}
