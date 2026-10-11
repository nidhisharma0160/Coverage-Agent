"use client";

import { useEffect, useRef } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { LogoMark } from "./Logo";
import { InsurerLogo } from "./InsurerLogo";
import {
  SIMULATED_INSURER_DISCLAIMER,
  insurerIdentityForPayerId,
  type InsurerIdentity,
} from "@/lib/insurers";

// The simulated insurer call, staged as two phones calling each other —
// the Coverage Agent on the left, the insurer on the right — with what's
// happening on the line animated between them.
//
// Accessibility: the transcript below the phones is the single accessible
// copy of every line. The phones, the signal and the live caption are
// decorative (aria-hidden) so screen readers never hear a line twice.

interface ParsedLine {
  speaker: string;
  text: string;
}

function parseLine(line: string): ParsedLine {
  const match = /^([A-Z][A-Z _]*):\s*([\s\S]*)$/.exec(line);
  return match
    ? { speaker: match[1], text: match[2] }
    : { speaker: "", text: line };
}

function speakerName(speaker: string, insurer: string): string {
  if (speaker === "AGENT") return "Coverage Agent";
  if (speaker === "REPRESENTATIVE") return `${insurer} rep`;
  if (speaker === "SYSTEM") return "Call log";
  return speaker;
}

const ease = [0.22, 1, 0.36, 1] as const;

function Waveform({ live }: { live: boolean }) {
  const reduce = useReducedMotion();
  const animate = live && !reduce;
  return (
    <div className="phoneWave">
      {Array.from({ length: 11 }, (_, i) => (
        <motion.span
          key={i}
          animate={
            animate ? { height: [6, 10 + ((i * 7) % 22), 6] } : { height: 6 }
          }
          transition={
            animate
              ? {
                  duration: 0.7 + (i % 4) * 0.12,
                  repeat: Infinity,
                  ease: "easeInOut",
                }
              : { duration: 0.3 }
          }
        />
      ))}
    </div>
  );
}

function Phone({
  side,
  speaking,
  live,
  status,
  insurer,
}: {
  side: "agent" | "insurer";
  speaking: boolean;
  live: boolean;
  status: string;
  insurer: InsurerIdentity;
}) {
  const reduce = useReducedMotion();
  return (
    <motion.div
      className={`phone phone-${side}` + (speaking ? " phoneSpeaking" : "")}
      animate={{ y: speaking && !reduce ? -8 : 0 }}
      transition={{ duration: 0.5, ease }}
    >
      <div className="phoneScreen">
        <div className="phoneIsland" />
        <div className="phoneStatus">
          <span>9:41</span>
          <span className="phoneStatusIcons" />
        </div>

        <div className="phoneCaller">
          <div className="phoneAvatarWrap">
            {speaking && !reduce && (
              <motion.span
                className="phoneAvatarRing"
                initial={{ scale: 0.9, opacity: 0.7 }}
                animate={{ scale: 1.6, opacity: 0 }}
                transition={{
                  duration: 1.4,
                  repeat: Infinity,
                  ease: "easeOut",
                }}
              />
            )}
            {side === "agent" ? (
              <div className="phoneAvatar">
                <LogoMark className="phoneAvatarMark" />
              </div>
            ) : (
              <div className="phoneAvatar phoneAvatarInsurer">
                <InsurerLogo insurer={insurer} className="phoneInsurerLogo" />
              </div>
            )}
          </div>
          {side === "agent" ? (
            <p className="phoneBrand">
              <span className="phoneBrandCoverage">Coverage</span>{" "}
              <em className="phoneBrandAgent">Agent</em>
            </p>
          ) : (
            <p className="phoneBrand phoneBrandInsurer">{insurer.name}</p>
          )}
          <p className="phoneSubtitle">
            {side === "agent" ? "Verification line" : "Provider benefits line"}
          </p>
        </div>

        <Waveform live={speaking && live} />
        <p className="phoneSpeakingLabel">{status}</p>

        <div className="phoneKeys">
          <span>
            <svg viewBox="0 0 24 24">
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />
            </svg>
          </span>
          <span>
            <svg viewBox="0 0 24 24" className="phoneKeyDots">
              {[6, 12, 18].flatMap((y) =>
                [6, 12, 18].map((x) => (
                  <circle key={`${x}-${y}`} cx={x} cy={y} r="1.6" />
                )),
              )}
            </svg>
          </span>
          <span className="phoneKeyEnd">
            <svg viewBox="0 0 24 24" className="phoneKeyHangup">
              <path d="M3.2 14.2c-.6-.6-.6-1.6.1-2.2C5.6 9.9 8.7 8.8 12 8.8s6.4 1.1 8.7 3.2c.7.6.7 1.6.1 2.2l-1.6 1.6c-.5.5-1.3.6-1.9.2l-1.9-1.2c-.5-.3-.7-.8-.7-1.3v-1.3c-1-.4-2-.5-2.7-.5s-1.7.1-2.7.5v1.3c0 .5-.3 1-.7 1.3l-1.9 1.2c-.6.4-1.4.3-1.9-.2z" />
            </svg>
          </span>
        </div>
      </div>
    </motion.div>
  );
}

function SignalWire({
  direction,
  live,
}: {
  direction: "right" | "left" | null;
  live: boolean;
}) {
  const reduce = useReducedMotion();
  const moving = live && direction !== null && !reduce;
  return (
    <div className="callWire">
      <span className="callWireLine" />
      {moving &&
        Array.from({ length: 5 }, (_, i) => (
          <motion.span
            key={`${direction}-${i}`}
            className="callWireDot"
            initial={{
              left: direction === "right" ? "0%" : "100%",
              opacity: 0,
            }}
            animate={{
              left: direction === "right" ? ["0%", "100%"] : ["100%", "0%"],
              opacity: [0, 1, 1, 0],
            }}
            transition={{
              duration: 1.6,
              repeat: Infinity,
              delay: i * 0.32,
              ease: "linear",
            }}
          />
        ))}
    </div>
  );
}

export function CallScene({
  transcript,
  payerId,
  currentLineIndex,
  currentSpeaker,
  playing,
  outcome,
  idleCaption = "Press Play to hear the conversation. Each line is highlighted in the transcript as it's spoken.",
  collapsibleTranscript = false,
}: {
  transcript: string[];
  payerId: string | null;
  currentLineIndex: number | null;
  currentSpeaker: string | null;
  playing: boolean;
  outcome: "confirmed" | "refused";
  /** Caption shown while no line is live (paused, finished, or not started). */
  idleCaption?: string;
  /** Tuck the transcript into a "Read the full transcript" disclosure. */
  collapsibleTranscript?: boolean;
}) {
  const reduce = useReducedMotion();
  const insurer = insurerIdentityForPayerId(payerId);
  const lines = transcript.map(parseLine);
  const transcriptRef = useRef<HTMLDivElement>(null);

  const holdLine = lines.find(
    (l) => l.speaker === "SYSTEM" && /on hold/i.test(l.text),
  );
  const holdMinutes = holdLine
    ? /(\d+)\s*minute/i.exec(holdLine.text)?.[1]
    : undefined;
  const spoken = lines
    .map((l, i) =>
      l.speaker === "AGENT" || l.speaker === "REPRESENTATIVE" ? i : -1,
    )
    .filter((i) => i >= 0);
  const lastSpoken = spoken[spoken.length - 1] ?? -1;

  const live = playing && currentLineIndex !== null;
  // A refused call never gets as far as reading numbers back.
  const phases = [
    "Dialing",
    holdMinutes ? `On hold · ${holdMinutes} min` : "On hold",
    "Connected",
    ...(outcome === "confirmed"
      ? ["Read-back checks", "Benefits confirmed"]
      : ["Rep declined"]),
  ];
  // While audio plays, phases light up as the call progresses; paused or
  // stepped manually, the whole recorded call is summarized.
  let reached = phases.length;
  if (live && currentLineIndex !== null && currentLineIndex < lastSpoken) {
    reached =
      outcome === "confirmed" && currentLineIndex > (spoken[1] ?? Infinity)
        ? 4
        : 3;
  }

  const liveLine =
    live && currentLineIndex !== null ? lines[currentLineIndex] : undefined;
  const direction = !live
    ? null
    : currentSpeaker === "AGENT"
      ? "right"
      : currentSpeaker === "REPRESENTATIVE"
        ? "left"
        : null;

  useEffect(() => {
    const box = transcriptRef.current;
    if (!box || currentLineIndex === null) return;
    const bubble = box.children[currentLineIndex] as HTMLElement | undefined;
    // jsdom (tests) and very old browsers lack Element.scrollTo.
    if (!bubble || typeof box.scrollTo !== "function") return;
    box.scrollTo({
      top: bubble.offsetTop - box.clientHeight / 2 + bubble.clientHeight / 2,
      behavior: reduce ? "auto" : "smooth",
    });
  }, [currentLineIndex, reduce]);

  const transcriptEl = (
    <div
      ref={transcriptRef}
      className="callTranscript"
      // Scrollable, so it must be keyboard-reachable (WCAG 2.1.1).
      tabIndex={0}
      role="group"
      aria-label="Accessible call transcript and captions"
    >
      {lines.map((line, i) => {
        const isCurrent = currentLineIndex === i;
        const kind =
          line.speaker === "AGENT"
            ? "bubbleAgent"
            : line.speaker === "SYSTEM"
              ? "bubbleSystem"
              : "bubbleRep";
        return (
          <p
            key={i}
            className={`bubble ${kind}` + (isCurrent ? " bubbleCurrent" : "")}
            aria-current={isCurrent ? "true" : undefined}
          >
            {line.speaker && kind !== "bubbleSystem" && (
              <span className="bubbleSpeaker">
                {speakerName(line.speaker, insurer.name)}
              </span>
            )}
            <span className="bubbleText">{line.text}</span>
          </p>
        );
      })}
    </div>
  );

  return (
    <div className="callStage">
      <div className="callScene" aria-hidden="true">
        <div className="callAreaAgent">
          <Phone
            side="agent"
            insurer={insurer}
            speaking={live && currentSpeaker === "AGENT"}
            live={live}
            status={
              live
                ? currentSpeaker === "AGENT"
                  ? "Speaking"
                  : "Listening"
                : "On call"
            }
          />
        </div>

        <ol className="callPhases">
          {phases.map((phase, i) => {
            const done = i < reached;
            const failed =
              outcome === "refused" && i === phases.length - 1 && done;
            return (
              <motion.li
                key={phase}
                className={
                  "callPhase" +
                  (done ? " callPhaseDone" : "") +
                  (failed ? " callPhaseFailed" : "") +
                  (live && i === reached - 1 ? " callPhaseCurrent" : "")
                }
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, ease, delay: i * 0.12 }}
              >
                <span className="callPhaseDot" />
                {phase}
              </motion.li>
            );
          })}
        </ol>

        <div className="callAreaWire">
          <SignalWire direction={direction} live={live} />
        </div>

        <div className="callCaption">
          <AnimatePresence mode="wait" initial={false}>
            {liveLine ? (
              <motion.div
                key={currentLineIndex}
                className={
                  "callCaptionCard " +
                  (liveLine.speaker === "AGENT"
                    ? "callCaptionAgent"
                    : "callCaptionInsurer")
                }
                initial={{
                  opacity: 0,
                  x: liveLine.speaker === "AGENT" ? -24 : 24,
                }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, transition: { duration: 0.12 } }}
                transition={{ duration: 0.45, ease }}
              >
                <span className="callCaptionWho">
                  {speakerName(liveLine.speaker, insurer.name)}
                </span>
                <span className="callCaptionText">{liveLine.text}</span>
              </motion.div>
            ) : (
              <motion.div
                key="idle"
                className="callCaptionCard callCaptionIdle"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0, transition: { duration: 0.12 } }}
              >
                <span className="callCaptionWho">Recorded call</span>
                <span className="callCaptionText">{idleCaption}</span>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        <div className="callAreaInsurer">
          <Phone
            side="insurer"
            insurer={insurer}
            speaking={live && currentSpeaker === "REPRESENTATIVE"}
            live={live}
            status={
              live
                ? currentSpeaker === "REPRESENTATIVE"
                  ? "Speaking"
                  : "Listening"
                : "On call"
            }
          />
        </div>
      </div>

      <p className="callDisclaimer">{SIMULATED_INSURER_DISCLAIMER}</p>

      {collapsibleTranscript ? (
        <details className="callTranscriptDetails">
          <summary>Read the full call transcript</summary>
          {transcriptEl}
        </details>
      ) : (
        transcriptEl
      )}
    </div>
  );
}
