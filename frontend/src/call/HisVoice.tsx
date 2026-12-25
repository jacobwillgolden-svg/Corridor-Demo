import { useState } from "react";
import type { CallRecord } from "../call-record";
import { aboutIt, asText, inWords } from "./in-words";

/** After a call: how much of each of his lines was heard, and what stopped it. One tap to read it, one more to send it to somebody. */
export function HisVoice({ record }: { record: CallRecord }) {
  const [copied, setCopied] = useState("Copy it all");
  if (!record.lines.length) return null;
  const whole = record.lines.filter(({ end, written }) => end === "all" && !written).length;

  async function copy() {
    try {
      await navigator.clipboard.writeText(asText(record));
      setCopied("Copied");
    } catch {
      setCopied("Copying isn't allowed here. Mark the text above instead.");
    }
  }

  return (
    <details className="his-voice">
      <summary>
        How his voice came through: {whole} of {record.lines.length} whole
      </summary>
      <p>{aboutIt(record)}</p>
      <ol>
        {record.lines.map((line) => (
          <li key={line.line}>{inWords(line)}</li>
        ))}
      </ol>
      <button type="button" onClick={() => void copy()}>
        {copied}
      </button>
    </details>
  );
}
