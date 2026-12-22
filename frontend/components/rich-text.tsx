import { Fragment } from "react";

/** Bold, code, lists and paragraphs. The text becomes React text nodes, so it can never add HTML. */
export function RichText({ text }: { text: string }) {
  const blocks: { list: boolean; lines: string[] }[] = [];
  for (const line of text.split("\n")) {
    const item = /^\s*(?:[-*•]|\d+\.)\s+(.*)$/.exec(line);
    const last = blocks.at(-1);
    if (item) {
      if (last?.list) last.lines.push(item[1] ?? "");
      else blocks.push({ list: true, lines: [item[1] ?? ""] });
    } else if (!line.trim()) {
      if (last?.lines.length) blocks.push({ list: false, lines: [] });
    } else if (last && !last.list) {
      last.lines.push(line);
    } else {
      blocks.push({ list: false, lines: [line] });
    }
  }
  return (
    <div className="space-y-2">
      {blocks
        .filter((b) => b.lines.length)
        .map((block, i) =>
          block.list ? (
            <ul key={i} className="list-disc space-y-0.5 pl-5">
              {block.lines.map((line, n) => (
                <li key={n}>
                  <Inline text={line} />
                </li>
              ))}
            </ul>
          ) : (
            <p key={i}>
              {block.lines.map((line, n) => (
                <Fragment key={n}>
                  {n > 0 && <br />}
                  <Inline text={line} />
                </Fragment>
              ))}
            </p>
          ),
        )}
    </div>
  );
}

function Inline({ text }: { text: string }) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <span key={i} className="break-all">
          {part.slice(1, -1)}
        </span>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}
