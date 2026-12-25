import { useState } from "react";
import { asText, inWords, type CallRecord } from "../call-record";
import "./his-voice.css";

/** After a call: how much of each of his lines was heard, and what stopped it. One tap to read it, one more to send it to somebody. */
export function HisVoice({ record }: { record: CallRecord }) {
  const [copied, setCopied] = useState(false);
  if (!record.lines.length) return null;
  const whole = record.lines.filter(({ end }) => end === "all").length;

  async function copy() {
    try {
      await navigator.clipboard.writeText(asText(record));
      setCopied(true);
    } catch {
      setCopied(false); // Not allowed here. The text stands above, to be marked by hand.
    }
  }

  return (
    <details className="his-voice">
      <summary>
        How his voice came through: {whole} of {record.lines.length} lines to the end
      </summary>
      <ol>
        {record.lines.map((line) => (
          <li key={line.line}>{inWords(line)}</li>
        ))}
      </ol>
      <button type="button" onClick={() => void copy()}>
        {copied ? "Copied" : "Copy it all"}
      </button>
    </details>
  );
}
