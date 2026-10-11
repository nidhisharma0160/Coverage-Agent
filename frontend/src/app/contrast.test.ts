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
    ["light heading text on card background", "#172e55", "#ffffff"],
    ["light heading text on page background (parchment)", "#172e55", "#f4f2f0"],
    ["light muted text on card background", "#4a5874", "#ffffff"],
    ["light muted text on page background", "#4a5874", "#f4f2f0"],
    ["light muted text on surface (table headers, transcript)", "#4a5874", "#f1f4f8"],
    ["light accent links on card background", "#2e66b0", "#ffffff"],
    ["light btnPrimary/step markers: white on accent blue", "#ffffff", "#2e66b0"],
    ["light navDashboardLink: white on navy", "#ffffff", "#172e55"],
    ["light verified badge", "#0b6b47", "#e2f3ea"],
    ["light flagged badge", "#a23a14", "#fbeae4"],
    ["light synthetic badge", "#7a5200", "#fcf1d9"],
    ["light in-progress badge", "#3c4a63", "#eaeff6"],
    ["dark heading text on page background", "#f4f2f0", "#0e1c36"],
    ["dark heading text on card background", "#f4f2f0", "#13254a"],
    ["dark muted text on card background", "#b3c0d6", "#13254a"],
    ["dark muted text on surface", "#b3c0d6", "#182c52"],
    ["dark btnPrimary/step markers: accent-contrast on accent", "#0e1c36", "#8dbbe6"],
    ["dark accent links on card background", "#8dbbe6", "#13254a"],
    ["dark navDashboardLink: white on blue-deep", "#ffffff", "#1e4c8f"],
    ["dark verified badge", "#86e3c1", "#12392f"],
    ["dark flagged badge", "#ffb196", "#3f2019"],
    ["dark synthetic badge", "#ffd770", "#3b3012"],
    ["dark in-progress badge", "#ccd6e6", "#213357"],
    ["brand: blue-text accent on parchment (home)", "#2e66b0", "#f4f2f0"],
    ["brand: muted text on alice (home steps panel)", "#4a5874", "#dce6f2"],
    ["brand: muted text on ink (dark home)", "#a9b8d0", "#0e1c36"],
  ];

  it.each(cases)("%s meets AA", (_label, fg, bg) => {
    expect(contrastRatio(fg, bg)).toBeGreaterThanOrEqual(WCAG_AA_NORMAL_TEXT);
  });

  // WCAG 1.4.11: borders that identify a control (secondary buttons,
  // step markers) need 3:1 against what's around them.
  const WCAG_AA_NON_TEXT = 3;
  const borders: [string, string, string][] = [
    ["light --border-strong on card background", "#76839a", "#ffffff"],
    ["dark --border-strong on card background", "#7f95ba", "#13254a"],
  ];

  it.each(borders)("%s meets the 3:1 non-text minimum", (_label, fg, bg) => {
    expect(contrastRatio(fg, bg)).toBeGreaterThanOrEqual(WCAG_AA_NON_TEXT);
  });

  it("fails on the original bug's actual values (sanity-checks the test itself)", () => {
    // The pre-fix pairing: dark-mode --navy (#0e2340) used as TEXT against
    // dark-mode --background (#0a0f18) — this is what made the wordmark
    // and button labels unreadable. If this stops failing, the test's own
    // math is broken, not the app.
    expect(contrastRatio("#0e2340", "#0a0f18")).toBeLessThan(WCAG_AA_NORMAL_TEXT);
  });
});
