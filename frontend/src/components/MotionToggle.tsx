"use client";

import { useState } from "react";

// Pause/play control for the hero's looping decorative motion (bobbing
// chips, floating card, drifting rings). WCAG 2.2 SC 2.2.2: anything that
// moves automatically for more than 5 seconds needs a way to pause it.
// The section's CSS reads data-motion="paused" to stop every loop.
export function MotionToggle() {
  const [paused, setPaused] = useState(false);

  return (
    <button
      type="button"
      className="motionToggle"
      aria-pressed={paused}
      onClick={(e) => {
        const next = !paused;
        setPaused(next);
        e.currentTarget.closest("section")?.setAttribute("data-motion", next ? "paused" : "playing");
      }}
    >
      <svg viewBox="0 0 16 16" aria-hidden="true">
        {paused ? <path d="M5 3.5v9l7.5-4.5z" /> : <path d="M4.5 3.5h2.5v9H4.5zM9 3.5h2.5v9H9z" />}
      </svg>
      {paused ? "Play motion" : "Pause motion"}
    </button>
  );
}
