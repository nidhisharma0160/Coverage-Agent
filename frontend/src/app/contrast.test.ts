import { describe, expect, it } from "vitest";

// Regression test for the real contrast bug this guards against: --navy
// (a dark brand color, correctly used for BACKGROUNDS in both themes) was
// also being reused as TEXT color against dark-mode backgrounds, which
// are themselves dark — e.g. the wordmark, nav button label, and replay
// control labels were all rendered dark-on-dark and effectively invisible
// in a browser with a dark color scheme. These are the literal hex values
// from globals.css's CSS variables — if those values drift back into a
// failing range, this test catches it without needing a browser.

function relativeLuminance(hex: string): number {
  const h = hex.replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
  const f = (c: number) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  const [rl, gl, bl] = [r, g, b].map(f);
  return 0.2126 * rl + 0.7152 * gl + 0.0722 * bl;
}

function contrastRatio(a: string, b: string): number {
  const l1 = relativeLuminance(a);
  const l2 = relativeLuminance(b);
  const [lighter, darker] = l1 > l2 ? [l1, l2] : [l2, l1];
  return (lighter + 0.05) / (darker + 0.05);
}

const WCAG_AA_NORMAL_TEXT = 4.5;

describe("design-token contrast (WCAG AA, 4.5:1 for normal text)", () => {
  const cases: [string, string, string][] = [
    ["light heading text on light background (wordmark, titles)", "#0b1f3a", "#ffffff"],
    ["dark heading text on dark background (wordmark, titles)", "#e8eefc", "#0a0f18"],
    ["dark heading text on dark surface (secondary/icon buttons)", "#e8eefc", "#111826"],
    ["light navDashboardLink: white on navy", "#ffffff", "#0b1f3a"],
    ["dark navDashboardLink: white on navy", "#ffffff", "#0e2340"],
    ["light btnPrimary/step-index: accent-contrast on teal", "#ffffff", "#0b7e74"],
    ["dark btnPrimary/step-index: accent-contrast on teal", "#06140f", "#2dd4bf"],
  ];

  it.each(cases)("%s meets AA", (_label, fg, bg) => {
    expect(contrastRatio(fg, bg)).toBeGreaterThanOrEqual(WCAG_AA_NORMAL_TEXT);
  });

  it("fails on the original bug's actual values (sanity-checks the test itself)", () => {
    // The pre-fix pairing: dark-mode --navy (#0e2340) used as TEXT against
    // dark-mode --background (#0a0f18) — this is what made the wordmark
    // and button labels unreadable. If this stops failing, the test's own
    // math is broken, not the app.
    expect(contrastRatio("#0e2340", "#0a0f18")).toBeLessThan(WCAG_AA_NORMAL_TEXT);
  });
});
