"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { CallScene } from "./CallScene";
import { ComparisonViz, type ComparisonRow } from "./StepVisual";

// Animated snapshots of the successful verification (DEMO-A-SUCCESS) for
// the home page. They read only static files that ship with the site (the
// call's audio manifest) or fixed values from that scenario, so the
// marketing page never depends on the API being up. No audio plays here.

const MANIFEST_URL = "/audio/demo-a-success/manifest.json";

interface ManifestLine {
  speaker: string;
  text: string;
}

function useInViewOnce<T extends Element>(threshold = 0.35) {
  const ref = useRef<T>(null);
  // Always starts false so the server render and the first client render
  // match (no hydration mismatch); visibility is only known in the browser.
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || inView) return undefined;
    // Without IntersectionObserver (tests, very old browsers) treat it as
    // visible right away.
    if (typeof IntersectionObserver === "undefined") {
      const id = window.setTimeout(() => setInView(true), 0);
      return () => window.clearTimeout(id);
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry?.isIntersecting) {
          setInView(true);
          observer.disconnect();
        }
      },
      { threshold },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [inView, threshold]);
  return [ref, inView] as const;
}

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

// Time each caption stays up, from its length (the manifest has no
// durations for these lines).
function lineDurationMs(text: string): number {
  return Math.min(Math.max(text.length * 55, 1700), 5200);
}

export function CallSnapshot() {
  const [lines, setLines] = useState<ManifestLine[]>([]);
  const [pos, setPos] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [done, setDone] = useState(false);
  const [ref, inView] = useInViewOnce<HTMLDivElement>();
  const autoStarted = useRef(false);

  useEffect(() => {
    let cancelled = false;
    fetch(MANIFEST_URL)
      .then((res) => (res.ok ? (res.json() as Promise<{ lines: ManifestLine[] }>) : null))
      .then((data) => {
        if (!cancelled && data) setLines(data.lines);
      })
      .catch(() => {
        // Non-fatal: the phones and phases still render without captions.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const spoken = lines
    .map((l, i) => (l.speaker === "AGENT" || l.speaker === "REPRESENTATIVE" ? i : -1))
    .filter((i) => i >= 0);

  // Start once, the first time the section scrolls into view (never for
  // reduced-motion users, who can press Play).
  useEffect(() => {
    if (!inView || autoStarted.current || spoken.length === 0 || prefersReducedMotion()) return;
    autoStarted.current = true;
    const id = window.setTimeout(() => setPlaying(true), 400);
    return () => window.clearTimeout(id);
  }, [inView, spoken.length]);

  const currentIndex = spoken[pos];
  useEffect(() => {
    if (!playing || currentIndex === undefined) return undefined;
    const id = window.setTimeout(() => {
      if (pos + 1 < spoken.length) {
        setPos(pos + 1);
      } else {
        setPlaying(false);
        setDone(true);
      }
    }, lineDurationMs(lines[currentIndex]?.text ?? ""));
    return () => window.clearTimeout(id);
  }, [playing, pos, currentIndex, spoken.length, lines]);

  function handleControl() {
    if (done) {
      setPos(0);
      setDone(false);
      setPlaying(true);
    } else {
      setPlaying((p) => !p);
    }
  }

  const started = playing || pos > 0;
  return (
    <div ref={ref}>
      <CallScene
        transcript={lines.map((l) => `${l.speaker}: ${l.text}`)}
        payerId="HARBORVIEW_INCOMPLETE"
        currentLineIndex={started && !done ? (currentIndex ?? null) : null}
        currentSpeaker={started && !done ? (lines[currentIndex]?.speaker ?? null) : null}
        playing={playing}
        outcome="confirmed"
        idleCaption={
          done
            ? "Every benefit confirmed on a read-back. The case moves on to validation."
            : "Electronic eligibility came back incomplete, so the agent calls the insurer."
        }
        collapsibleTranscript
      />
      <div className="snapshotControls">
        <button type="button" className="glassBtn glassBtnSolid" onClick={handleControl}>
          {playing ? "Pause call" : done ? "Replay call" : started ? "Resume call" : "Play call"}
        </button>
        <Link href="/demo" className="snapshotLink">
          See the full replay with audio <span aria-hidden="true">→</span>
        </Link>
      </div>
    </div>
  );
}

// Values the success scenario's insurer confirmed on the call.
const CHECK_ROWS: ComparisonRow[] = [
  { field: "active", agent: "Yes", insurer: "Yes", ok: true },
  { field: "covered", agent: "Yes", insurer: "Yes", ok: true },
  { field: "coinsurance_percent", agent: "80%", insurer: "80%", ok: true },
  { field: "deductible_remaining", agent: "$50.00", insurer: "$50.00", ok: true },
  { field: "annual_max_remaining", agent: "$1,000.00", insurer: "$1,000.00", ok: true },
];

export function CheckSnapshot() {
  const [ref, inView] = useInViewOnce<HTMLDivElement>();
  const [run, setRun] = useState(0);
  return (
    <div ref={ref}>
      {/* The animation finishes in about four seconds, so no pause control
          is needed (WCAG 2.2.2); Replay remounts it. Hidden from assistive
          tech, like the demo's visuals; the summary below carries it. */}
      <div className="stepVisual snapshotCheck" aria-hidden="true">
        {inView ? (
          <ComparisonViz key={run} rows={CHECK_ROWS} rejected={false} pace={1} />
        ) : (
          <div className="snapshotCheckPlaceholder" />
        )}
      </div>
      <p className="visuallyHidden">
        All five benefit fields the agent reported matched what the insurer
        confirmed: plan active, procedure covered, plan pays 80%, $50.00
        deductible left, $1,000.00 annual maximum left.
      </p>
      <div className="snapshotControls">
        <button type="button" className="glassBtn glassBtnSolid" onClick={() => setRun((r) => r + 1)}>
          Replay check
        </button>
        <Link href="/demo" className="snapshotLink">
          See all three scenarios <span aria-hidden="true">→</span>
        </Link>
      </div>
    </div>
  );
}
