import { describe, expect, it } from "vitest";
import { readFileSync, existsSync, statSync } from "node:fs";
import { join } from "node:path";

// Same intent as audioManifest.test.ts, extended to the refusal/conflict
// scenarios' manifests. Both reuse DEMO-A-SUCCESS's existing MP3s for
// byte-identical dialogue via absolute "/audio/..." paths rather than
// resynthesizing them — this verifies those absolute references actually
// resolve on disk, not just that they look well-formed.

const PUBLIC_DIR = join(process.cwd(), "public");

interface ManifestLine {
  index: number;
  speaker: string;
  text: string;
  audio_file: string | null;
  duration_ms: number | null;
}

function resolveOnDisk(audioFile: string, ownDir: string): string {
  return audioFile.startsWith("/")
    ? join(PUBLIC_DIR, audioFile)
    : join(ownDir, audioFile);
}

describe.each([
  ["demo-b-refusal", "DEMO-B-REFUSAL"],
  ["demo-c-conflict", "DEMO-C-CONFLICT"],
])("%s audio manifest (real files on disk)", (slug, apptId) => {
  const dir = join(PUBLIC_DIR, "audio", slug);
  const manifestPath = join(dir, "manifest.json");

  it("manifest.json exists, parses, and has contiguous indices", () => {
    expect(existsSync(manifestPath)).toBe(true);
    const manifest = JSON.parse(readFileSync(manifestPath, "utf-8"));
    expect(manifest.appt_id).toBe(apptId);
    const lines: ManifestLine[] = manifest.lines;
    expect(Array.isArray(lines)).toBe(true);
    expect(lines.length).toBeGreaterThan(0);
    lines.forEach((line, position) => expect(line.index).toBe(position));
  });

  it("every non-null audio_file (own-directory or reused absolute path) exists on disk", () => {
    const manifest = JSON.parse(readFileSync(manifestPath, "utf-8"));
    const lines: ManifestLine[] = manifest.lines;
    const spoken = lines.filter((l) => l.audio_file !== null);

    for (const line of spoken) {
      const filePath = resolveOnDisk(line.audio_file as string, dir);
      expect(
        existsSync(filePath),
        `missing file for line ${line.index}: ${line.audio_file}`,
      ).toBe(true);
    }
  });

  it("SYSTEM-speaker lines never have an audio file", () => {
    const manifest = JSON.parse(readFileSync(manifestPath, "utf-8"));
    const lines: ManifestLine[] = manifest.lines;
    for (const line of lines.filter((l) => l.speaker === "SYSTEM")) {
      expect(line.audio_file).toBeNull();
    }
  });
});

describe("demo-b-refusal: the approved refusal line", () => {
  it("has synthesized audio (Polly-approved) that exists and is nonempty on disk", () => {
    const dir = join(PUBLIC_DIR, "audio", "demo-b-refusal");
    const manifest = JSON.parse(readFileSync(join(dir, "manifest.json"), "utf-8"));
    const lines: ManifestLine[] = manifest.lines;
    const refusalLine = lines.find((l) => l.speaker === "REPRESENTATIVE");
    expect(refusalLine).toBeTruthy();
    expect(refusalLine?.audio_file).toBe("line-03-representative.mp3");

    const filePath = join(dir, refusalLine?.audio_file as string);
    expect(existsSync(filePath)).toBe(true);
    expect(statSync(filePath).size).toBeGreaterThan(0);
  });
});
