import { describe, expect, it } from "vitest";
import { readFileSync, existsSync } from "node:fs";
import { join } from "node:path";

// Reads the REAL, already-generated manifest and MP3s from disk — not a
// mock — so this actually catches "manifest references a file that isn't
// there" or "index/filename drifted apart", which a mocked unit test
// cannot. These are the exact two failure modes Task 2 asked to rule out.

const AUDIO_DIR = join(process.cwd(), "public", "audio", "demo-a-success");
const MANIFEST_PATH = join(AUDIO_DIR, "manifest.json");

interface ManifestLine {
  index: number;
  speaker: string;
  text: string;
  audio_file: string | null;
  duration_ms: number | null;
}

describe("demo-a-success audio manifest (real files on disk)", () => {
  it("manifest.json exists and parses", () => {
    expect(existsSync(MANIFEST_PATH)).toBe(true);
    const manifest = JSON.parse(readFileSync(MANIFEST_PATH, "utf-8"));
    expect(manifest.appt_id).toBe("DEMO-A-SUCCESS");
    expect(Array.isArray(manifest.lines)).toBe(true);
    expect(manifest.lines.length).toBeGreaterThan(0);
  });

  it("every referenced MP3 file actually exists at the expected static path", () => {
    const manifest = JSON.parse(readFileSync(MANIFEST_PATH, "utf-8"));
    const lines: ManifestLine[] = manifest.lines;
    const spoken = lines.filter((l) => l.audio_file !== null);
    expect(spoken.length).toBeGreaterThan(0);

    for (const line of spoken) {
      const filePath = join(AUDIO_DIR, line.audio_file as string);
      expect(existsSync(filePath), `missing file for line ${line.index}: ${line.audio_file}`).toBe(
        true,
      );
    }
  });

  it("every filename encodes its own line's index and speaker (no drift)", () => {
    const manifest = JSON.parse(readFileSync(MANIFEST_PATH, "utf-8"));
    const lines: ManifestLine[] = manifest.lines;

    for (const line of lines) {
      if (line.audio_file === null) continue;
      const expectedPrefix = `line-${String(line.index).padStart(2, "0")}-${line.speaker.toLowerCase()}`;
      expect(
        line.audio_file.startsWith(expectedPrefix),
        `line ${line.index} (${line.speaker}) has mismatched filename ${line.audio_file}`,
      ).toBe(true);
    }
  });

  it("SYSTEM-speaker lines never have an audio file", () => {
    const manifest = JSON.parse(readFileSync(MANIFEST_PATH, "utf-8"));
    const lines: ManifestLine[] = manifest.lines;
    const systemLines = lines.filter((l) => l.speaker === "SYSTEM");
    expect(systemLines.length).toBeGreaterThan(0);
    for (const line of systemLines) {
      expect(line.audio_file).toBeNull();
    }
  });

  it("indices are contiguous starting at 0, matching array position", () => {
    const manifest = JSON.parse(readFileSync(MANIFEST_PATH, "utf-8"));
    const lines: ManifestLine[] = manifest.lines;
    lines.forEach((line, position) => {
      expect(line.index).toBe(position);
    });
  });
});
