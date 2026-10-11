"use client";

import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { fetchCase, ApiError } from "@/lib/api";
import type { CaseRecord, ToolCallRecord } from "@/lib/types";
import type { DemoScenario } from "@/lib/demoScenarios";
import { friendlyActionLabel } from "@/lib/actionLabels";
import { fieldLabel } from "@/lib/fieldLabels";
import { LoadingState, ErrorState } from "@/components/StateBlocks";
import { VerifiedBenefitPanel } from "@/components/VerifiedBenefitPanel";
import { EstimatePanel } from "@/components/EstimatePanel";
import { EscalationPanel } from "@/components/EscalationPanel";
import { MismatchPanel } from "@/components/MismatchPanel";
import { CallScene } from "@/components/CallScene";
import { StepVisual } from "@/components/StepVisual";
import { motion } from "motion/react";

// This replay narrates a real, persisted CaseRecord for whichever demo
// scenario is passed in — it is not a live agent run, and every fact shown
// (tool sequence, transcript, benefit fields, estimate, escalation) comes
// from that record itself, never fabricated here. The three scenarios do
// not share a tool sequence (see infra/stacks/coverage_agent_dashboard_
// stack.py's APPROVED_DEMO_APPT_IDS): a successful run reaches
// write_record, a refused call and a validation mismatch both end at
// escalate instead.
const STEP_DURATION_MS = 4500;

interface ManifestLine {
  index: number;
  speaker: string;
  text: string;
  audio_file: string | null;
  duration_ms: number | null;
}

interface Manifest {
  appt_id: string;
  lines: ManifestLine[];
}

interface ReplayStep {
  tool: string;
  turn: number;
  outcomeSummary: string;
  explanation: string;
}

// Outcome-aware, per-tool explanation grounded only in what the record
// itself reports (the outcome_summary string and, for a mismatch, the
// structured escalation.mismatches entries) — never a guess about what the
// model or payer "must have" done.
function explanationFor(entry: ToolCallRecord, record: CaseRecord): string {
  const { tool, outcome_summary: outcome } = entry;

  if (tool === "check_eligibility") {
    if (outcome.includes("unsupported")) {
      return "The agent checks Stedi's electronic eligibility API first, the cheapest and fastest check. This payer doesn't support electronic eligibility at all, so the agent falls back to a phone call.";
    }
    return "The agent calls Stedi's electronic eligibility API first, the cheapest and fastest check. The response confirms the plan is active but doesn't include every benefit field, so the agent moves on rather than guessing.";
  }

  if (tool === "phone_insurer") {
    if (outcome.includes("failed")) {
      return "Because electronic eligibility didn't return enough information, the agent places a simulated call to the insurer. The representative declines to continue with an automated caller, so the call ends without confirmed benefits.";
    }
    return "Because electronic eligibility was incomplete, the agent places a simulated call to the insurer and asks the five benefit questions, reading every number back to catch mishearing.";
  }

  if (tool === "submit_coverage") {
    const mismatch = record.escalation?.mismatches[0];
    if (outcome.includes("REJECTED") && mismatch) {
      return `The agent reports ${fieldLabel(mismatch.field)} as ${String(mismatch.model_value)}. Deterministic code checks this against what the insurer actually confirmed on the call (${String(mismatch.payer_value)}) and rejects the mismatch before anything is written.`;
    }
    return "The agent reports the benefit values it was given. Deterministic code, not the model, checks each field against the insurer's confirmed values before anything is accepted.";
  }

  if (tool === "write_record") {
    return "With validation passed, the patient's estimated portion is computed in plain code and the finished record is written. It's never a dollar amount the model invented itself.";
  }

  if (tool === "escalate") {
    return (
      record.escalation?.message ??
      "Unknown or conflicting information is never guessed or defaulted. The case is handed to a coordinator instead."
    );
  }

  return "The agent completed this step; see the outcome below.";
}

function buildSteps(record: CaseRecord): ReplayStep[] {
  return record.trace.map((entry) => ({
    tool: entry.tool,
    turn: entry.turn,
    outcomeSummary: entry.outcome_summary,
    explanation: explanationFor(entry, record),
  }));
}

// Most lines live in the scenario's own /audio/<slug>/ directory. A few
// lines in the refusal/conflict scenarios are byte-identical dialogue
// already synthesized for the success scenario; those are referenced by
// an absolute "/audio/..." path in the manifest rather than resynthesized,
// which this leaves untouched — an absolute path is used as-is instead of
// being prefixed again.
function resolveAudioUrl(manifestUrl: string, audioFile: string): string {
  if (audioFile.startsWith("/")) return audioFile;
  const base = manifestUrl.slice(0, manifestUrl.lastIndexOf("/") + 1);
  return base + audioFile;
}

function usePrefersReducedMotion(): boolean {
  // Lazy initializer reads the current value synchronously during render,
  // not via setState in an effect — the effect below only subscribes to
  // future changes, setting state inside the "change" listener callback
  // (reacting to a real external event, the sanctioned pattern).
  const [reduced, setReduced] = useState(() =>
    typeof window !== "undefined" && window.matchMedia
      ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
      : false,
  );
  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const listener = (e: MediaQueryListEvent) => setReduced(e.matches);
    query.addEventListener("change", listener);
    return () => query.removeEventListener("change", listener);
  }, []);
  return reduced;
}

export function AgentDemoReplay({ scenario }: { scenario: DemoScenario }) {
  const [record, setRecord] = useState<CaseRecord | null | undefined>(undefined);
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stepIndex, setStepIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(false);
  const [phoneLineIndex, setPhoneLineIndex] = useState(0);
  const [hasStarted, setHasStarted] = useState(false);
  const [audioErrorLine, setAudioErrorLine] = useState<number | null>(null);

  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  // Which phoneLineIndex, if any, handlePlay() already started play() for
  // synchronously within its own click — lets the phone-step effect below
  // avoid calling play() a second time for that same line.
  const syncStartedLineRef = useRef<number | null>(null);
  const reducedMotion = usePrefersReducedMotion();

  useEffect(() => {
    let cancelled = false;
    fetchCase(scenario.apptId)
      .then((data) => {
        if (!cancelled) setRecord(data);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof ApiError ? err.message : "Failed to load the demo case.");
      });
    fetch(scenario.audioManifestUrl)
      .then((res) => (res.ok ? (res.json() as Promise<Manifest>) : null))
      .then((data) => {
        if (!cancelled) setManifest(data);
      })
      .catch(() => {
        // Missing/unreachable audio manifest is non-fatal: the replay still
        // works as a visual + text transcript walkthrough without audio.
        if (!cancelled) setManifest(null);
      });
    return () => {
      cancelled = true;
    };
  }, [scenario.apptId, scenario.audioManifestUrl]);

  const steps = useMemo(() => (record ? buildSteps(record) : []), [record]);
  const lastIndex = Math.max(steps.length - 1, 0);

  const phoneAudioLines = useMemo(
    () => (manifest ? manifest.lines.filter((l) => l.audio_file !== null) : []),
    [manifest],
  );

  const isPhoneStep = steps[stepIndex]?.tool === "phone_insurer";
  const hasPhoneAudio = phoneAudioLines.length > 0;

  // Apply mute to the live <audio> element without interrupting playback.
  useEffect(() => {
    if (audioRef.current) audioRef.current.muted = muted;
  }, [muted]);

  // Clean up playback on unmount/route change: pause, detach the source,
  // and clear any pending timer so nothing keeps playing in the background.
  // Keyed on `record` (not []): the <audio> element only exists once the
  // case has loaded (it's past the loading/error early-returns), so this
  // effect must re-run after that render to capture a valid ref — an
  // empty-deps effect would run during the earlier loading render, before
  // the element ever mounted, and permanently capture null. The node is
  // captured into a closure variable, rather than re-read from
  // audioRef.current inside the cleanup, because React detaches refs
  // during the mutation phase, before passive-effect cleanups run — by
  // the time this cleanup fires on unmount, audioRef.current itself would
  // already be null.
  useEffect(() => {
    if (record === undefined) return undefined;
    const audioEl = audioRef.current;
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (audioEl) {
        audioEl.pause();
        audioEl.removeAttribute("src");
      }
    };
  }, [record]);

  // Non-audio steps: fixed-duration auto-advance timer.
  useEffect(() => {
    if (!playing || (isPhoneStep && hasPhoneAudio)) return undefined;
    timerRef.current = setInterval(() => {
      setStepIndex((current) => {
        const next = current + 1;
        if (next >= lastIndex) {
          setPlaying(false);
          return lastIndex;
        }
        if (steps[next]?.tool === "phone_insurer") setPhoneLineIndex(0);
        return next;
      });
    }, STEP_DURATION_MS);
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [playing, isPhoneStep, hasPhoneAudio, lastIndex, steps]);

  // Phone step: advance strictly on real media playback completion, never a
  // guessed timer. Does not leave the phone step while audio is playing —
  // only an explicit user skip (Step forward / jumping to another step)
  // does that; reaching the end of the last spoken line while `playing` is
  // still true advances to the next overall step automatically.
  useEffect(() => {
    if (!playing || !isPhoneStep || !hasPhoneAudio) return undefined;
    const line = phoneAudioLines[phoneLineIndex];
    // phoneLineIndex is always kept in bounds by the transition points
    // that enter/advance this step, so this is a defensive no-op, not a
    // real case — it deliberately avoids calling setState directly in the
    // effect body (see handleEnded/handleError below for the sanctioned
    // pattern: setState inside a callback reacting to a real media event).
    if (!line || !line.audio_file) return undefined;

    const audio = audioRef.current;
    if (!audio) return undefined;

    audio.muted = muted;
    // Only assign src when it's a different clip: assigning src (even the
    // same URL) makes the browser reload the media, which stops a clip
    // handlePlay() has just started inside the click — leaving the call
    // silent and stuck on its first line when Play is pressed on this step.
    if (!audio.src.endsWith(line.audio_file)) {
      audio.src = resolveAudioUrl(scenario.audioManifestUrl, line.audio_file);
    }

    const handleEnded = () => {
      if (phoneLineIndex + 1 < phoneAudioLines.length) {
        setPhoneLineIndex((i) => i + 1);
      } else if (stepIndex < lastIndex) {
        setStepIndex((i) => i + 1);
      } else {
        setPlaying(false);
      }
    };
    const handleError = () => {
      // Missing file or decode failure: skip this line rather than
      // getting stuck, and surface a visible (non-crashing) notice.
      setAudioErrorLine(line.index);
      handleEnded();
    };

    audio.addEventListener("ended", handleEnded);
    audio.addEventListener("error", handleError);
    // Only attempt play() here if handlePlay() didn't already start this
    // exact line synchronously (see syncStartedLineRef below). handlePlay
    // calls play() directly within the click's own call stack for the
    // first line, since browsers require that association for a fresh
    // play() to be allowed at all — this later useEffect runs after
    // React's commit, outside that gesture's call stack, and a rejected
    // promise there is silent audio failure, not a crash, which is
    // exactly why this was audible-broken despite every unit test
    // passing (jsdom never enforces this policy). A ref flag, not
    // audio.paused, is what dedupes the two call sites: paused is a
    // browser-reported side effect of play() that isn't guaranteed to be
    // simulated identically by every environment (it wasn't by the test
    // double here), whereas this ref reflects exactly what this
    // component itself already did.
    if (syncStartedLineRef.current === phoneLineIndex) {
      syncStartedLineRef.current = null;
    } else {
      audio.play().catch(() => {
        // Playback rejected (e.g. browser policy) — treat the same as a
        // synthesis error: skip forward rather than silently freezing.
        handleError();
      });
    }

    return () => {
      audio.removeEventListener("ended", handleEnded);
      audio.removeEventListener("error", handleError);
    };
  }, [
    playing,
    isPhoneStep,
    hasPhoneAudio,
    phoneLineIndex,
    stepIndex,
    lastIndex,
    phoneAudioLines,
    muted,
    scenario.audioManifestUrl,
  ]);

  if (error) return <ErrorState message={error} />;
  if (record === undefined) return <LoadingState label="Loading agent demo…" />;
  if (record === null) {
    return <ErrorState message={`Demo case "${scenario.apptId}" is not available.`} />;
  }

  const current = steps[stepIndex];
  const isFinalStep = stepIndex === lastIndex;
  const currentPhoneLine = isPhoneStep ? phoneAudioLines[phoneLineIndex] : undefined;
  const playLabel = !hasStarted ? "Play" : !playing ? "Resume" : "Play";

  function stopAudio() {
    if (audioRef.current) audioRef.current.pause();
  }

  function handlePlay() {
    setHasStarted(true);
    const startingOver = stepIndex >= lastIndex && !(isPhoneStep && hasPhoneAudio);
    if (startingOver) setStepIndex(0);
    setPlaying(true);

    // Start audio for the current phone line synchronously, inside this
    // click handler's own call stack — required for browsers to treat the
    // play() call as tied to the user's gesture. The phone-step effect
    // above still owns src/listener setup and skips its own play() call
    // when it finds the element already playing (see its `audio.paused`
    // check), so this isn't a duplicate invocation.
    if (!startingOver && isPhoneStep && hasPhoneAudio) {
      const line = phoneAudioLines[phoneLineIndex];
      const audio = audioRef.current;
      if (line?.audio_file && audio) {
        const targetUrl = resolveAudioUrl(scenario.audioManifestUrl, line.audio_file);
        audio.muted = muted;
        if (!audio.src.endsWith(line.audio_file)) audio.src = targetUrl;
        syncStartedLineRef.current = phoneLineIndex;
        audio.play().catch(() => setAudioErrorLine(line.index));
      }
    }
  }

  function handlePause() {
    setPlaying(false);
    stopAudio();
  }

  function handleRestart() {
    setPlaying(false);
    stopAudio();
    setHasStarted(false);
    setStepIndex(0);
    setPhoneLineIndex(0);
    setAudioErrorLine(null);
  }

  function handleStepForward() {
    setPlaying(false);
    stopAudio();
    setAudioErrorLine(null);
    const next = Math.min(stepIndex + 1, lastIndex);
    if (steps[next]?.tool === "phone_insurer") setPhoneLineIndex(0);
    setStepIndex(next);
  }

  function jumpToStep(index: number) {
    setPlaying(false);
    stopAudio();
    setAudioErrorLine(null);
    if (steps[index]?.tool === "phone_insurer") setPhoneLineIndex(0);
    setStepIndex(index);
  }

  // Stepped progress: the fill eases toward the next marker over the same
  // duration the auto-advance timer uses, and during the call it advances
  // line by line, so the bar always reflects where playback actually is.
  const markerSpan = Math.max(steps.length - 1, 1);
  let fillTarget = stepIndex;
  if (playing && isPhoneStep && hasPhoneAudio) {
    fillTarget = stepIndex + phoneLineIndex / phoneAudioLines.length;
  } else if (playing && stepIndex < lastIndex) {
    fillTarget = stepIndex + 1;
  }
  const fillPct = steps.length > 1 ? (fillTarget / markerSpan) * 100 : 100;
  // Stage run bar: timed to the auto-advance on normal steps, line by line
  // during the call, a quick fill when stepping manually, empty before Play.
  const runBarTimed = playing && !(isPhoneStep && hasPhoneAudio) && stepIndex < lastIndex;
  const runBarWidth = !hasStarted
    ? "0%"
    : playing && isPhoneStep && hasPhoneAudio
      ? `${((phoneLineIndex + 1) / phoneAudioLines.length) * 100}%`
      : "100%";
  const fillDurationMs =
    playing && !(isPhoneStep && hasPhoneAudio) && stepIndex < lastIndex
      ? STEP_DURATION_MS
      : 600;

  return (
    <div className="replay">
      <div className="replayNotice">
        <p className="simulatedTag">Replay of a recorded run, not a live agent invocation</p>
        <p className="replayNoticeText">
          This is a replay of a recorded synthetic demonstration case.
        </p>
      </div>

      {/* The real audio element — one at a time, src swapped per line.
          Captions are satisfied by the always-visible transcript below,
          which remains available regardless of mute state. */}
      <audio ref={audioRef} data-testid="replay-audio" />

      {reducedMotion && (
        <p className="demoBanner" role="status">
          Reduced motion is enabled, so decorative animation is minimized.
          Playback never starts on its own: press Play when you&apos;re
          ready, and you can pause or step through manually at any time.
        </p>
      )}

      <nav
        className="stepper"
        aria-label="Agent tool-call steps"
        style={{ "--stepper-count": steps.length } as CSSProperties}
      >
        <div
          className="stepperTrack"
          role="progressbar"
          aria-label="Replay progress"
          aria-valuemin={1}
          aria-valuemax={steps.length}
          aria-valuenow={stepIndex + 1}
          aria-valuetext={`Step ${stepIndex + 1} of ${steps.length}`}
        >
          <motion.div
            className={"stepperFill" + (playing ? " stepperFillLive" : "")}
            initial={false}
            animate={{ width: `${Math.min(fillPct, 100)}%` }}
            transition={{
              duration: fillDurationMs / 1000,
              ease: fillDurationMs === STEP_DURATION_MS ? "linear" : [0.22, 1, 0.36, 1],
            }}
          />
        </div>
        <ol
          className="stepperMarkers"
          style={{ gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))` }}
        >
          {steps.map((step, index) => (
            <li key={`${step.tool}-${step.turn}`}>
              <button
                type="button"
                className={
                  "stepperMarker" +
                  (index === stepIndex ? " stepperMarkerActive" : "") +
                  (index < stepIndex ? " stepperMarkerDone" : "")
                }
                onClick={() => jumpToStep(index)}
                aria-current={index === stepIndex ? "step" : undefined}
              >
                <span className="stepperDot" aria-hidden="true">
                  {index < stepIndex ? (
                    <svg viewBox="0 0 16 16">
                      <path d="m4 8.5 2.5 2.5L12 5.5" />
                    </svg>
                  ) : (
                    index + 1
                  )}
                </span>
                <span className="stepperLabel">{friendlyActionLabel(step.tool)}</span>
                <span className="stepperTool">{step.tool}</span>
              </button>
            </li>
          ))}
        </ol>
      </nav>

      <div className="replayControls" role="group" aria-label="Replay controls">
        <button
          type="button"
          className={"btn btnPrimary btnPlay" + (!hasStarted ? " btnPlayInvite" : "")}
          onClick={handlePlay}
          disabled={playing}
        >
          <svg className="btnPlayIcon" viewBox="0 0 16 16" aria-hidden="true">
            <path d="M4.5 3.2v9.6L12.8 8z" />
          </svg>
          {playLabel}
        </button>
        <button type="button" className="btn btnSecondary" onClick={handlePause} disabled={!playing}>
          Pause
        </button>
        <button type="button" className="btn btnSecondary" onClick={handleRestart}>
          Restart
        </button>
        <button
          type="button"
          className="btn btnSecondary"
          onClick={handleStepForward}
          disabled={stepIndex >= lastIndex}
        >
          Step forward
        </button>
        <button
          type="button"
          className="btn btnIcon"
          onClick={() => setMuted((m) => !m)}
          aria-pressed={muted}
        >
          {muted ? "Unmute" : "Mute"}
        </button>
        <span className="replayProgressLabel">
          Step {stepIndex + 1} of {steps.length}
        </span>
      </div>

      <div className="replayStage" aria-live="polite">
        {/* Per-step loading bar: fills over the step's on-screen time while
            playing (line by line during the call), so every step visibly
            runs. Decorative; progress is exposed by the stepper's
            progressbar role. */}
        <div className="stageRun" aria-hidden="true">
          <span className="stageRunLabel">
            {playing ? (
              <>
                <span className="stageRunPulse" />
                Running step {stepIndex + 1}
              </>
            ) : hasStarted ? (
              "Paused"
            ) : (
              "Ready - press Play"
            )}
          </span>
          <div className="stageRunTrack">
            <motion.span
              key={`${stepIndex}-${playing}`}
              className="stageRunFill"
              initial={{ width: "0%" }}
              animate={{ width: runBarWidth }}
              transition={{
                duration: runBarTimed ? STEP_DURATION_MS / 1000 : 1.2,
                ease: runBarTimed ? "linear" : [0.22, 1, 0.36, 1],
              }}
            />
          </div>
        </div>

        <div className="replayStageHead" key={stepIndex}>
          <p className="replayStageEyebrow">Step {stepIndex + 1}</p>
          <h2 className="replayStageTitle">{friendlyActionLabel(current.tool)}</h2>
          <p className="replayStageExplanation">{current.explanation}</p>
          <div className="replayOutcome">
            <p className="fieldLabel">Recorded outcome</p>
            <p className="replayOutcomeValue">{current.outcomeSummary}</p>
          </div>
        </div>

        {!isPhoneStep && (
          <StepVisual
            key={`viz-${stepIndex}-${playing}`}
            tool={current.tool}
            outcome={current.outcomeSummary}
            record={record}
            playing={playing}
          />
        )}

        {isPhoneStep && record.transcript && (
          <div className="replayCall">
            <div className="replayCallHead">
              <p className="simulatedTag">SIMULATED INSURER CONVERSATION</p>
              {currentPhoneLine && (
                <p
                  className="replayNowSpeaking"
                  aria-label={`Current speaker: ${currentPhoneLine.speaker}`}
                >
                  Now speaking: {currentPhoneLine.speaker}
                </p>
              )}
            </div>
            {audioErrorLine !== null && (
              <p className="stateBlockError replayAudioError">
                Audio for one line could not be played; continuing with the
                transcript.
              </p>
            )}
            <CallScene
              transcript={record.transcript}
              payerId={record.payer_id}
              currentLineIndex={hasPhoneAudio && currentPhoneLine ? currentPhoneLine.index : null}
              currentSpeaker={currentPhoneLine?.speaker ?? null}
              playing={playing}
              outcome={current.outcomeSummary.includes("failed") ? "refused" : "confirmed"}
            />
          </div>
        )}

        {current.tool === "submit_coverage" && record.verified_benefit && (
          <VerifiedBenefitPanel benefit={record.verified_benefit} />
        )}

        {isFinalStep && (
          <div className="replayFinal">
            <p className="fieldLabel">Final status</p>
            <p
              className={
                "replayFinalStatus " +
                (record.status === "verified" ? "replayFinalVerified" : "replayFinalFlagged")
              }
            >
              {record.status === "verified" ? "VERIFIED" : "FLAGGED"}
            </p>
            {record.status === "verified" && record.patient_portion && (
              <EstimatePanel
                portion={record.patient_portion}
                apptId={record.appt_id}
                payerId={record.payer_id}
                procedureCodes={record.procedure_codes}
                issuedAt={record.updated_at}
              />
            )}
            {record.status !== "verified" && record.escalation && (
              <>
                <EscalationPanel escalation={record.escalation} />
                <MismatchPanel mismatches={record.escalation.mismatches} />
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
