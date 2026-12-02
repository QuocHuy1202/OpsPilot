import type { ReactNode } from "react";

function renderInline(text: string): ReactNode[] {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
      return (
        <code key={idx} className="rounded bg-black/20 px-1.5 py-0.5 font-mono text-[12px]">
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length >= 4) {
      return (
        <strong key={idx} className="font-semibold">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export function AssistantMarkdown({ content }: { content: string }) {
  const segments = content.split(/(```[\s\S]*?```)/g);

  return (
    <div className="space-y-2 leading-relaxed">
      {segments.map((seg, sIdx) => {
        if (seg.startsWith("```") && seg.endsWith("```")) {
          const codeBody = seg.replace(/^```[a-zA-Z0-9_-]*\n?/, "").replace(/```$/, "");
          return (
            <pre
              key={sIdx}
              className="overflow-x-auto rounded-lg bg-black/30 p-3 font-mono text-xs"
            >
              <code>{codeBody}</code>
            </pre>
          );
        }

        const lines = seg.split("\n");
        const nodes: ReactNode[] = [];
        let listItems: string[] = [];

        const flushList = (keyPrefix: string) => {
          if (listItems.length > 0) {
            nodes.push(
              <ul key={`${keyPrefix}-ul`} className="list-disc pl-5 space-y-1">
                {listItems.map((item, i) => (
                  <li key={i}>{renderInline(item)}</li>
                ))}
              </ul>,
            );
            listItems = [];
          }
        };

        lines.forEach((line, lIdx) => {
          const trimmed = line.trim();
          if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
            listItems.push(trimmed.slice(2));
          } else {
            flushList(`${sIdx}-${lIdx}`);
            if (trimmed) {
              nodes.push(<p key={`${sIdx}-${lIdx}-p`}>{renderInline(line)}</p>);
            }
          }
        });
        flushList(`${sIdx}-end`);

        return (
          <div key={sIdx} className="space-y-1.5">
            {nodes}
          </div>
        );
      })}
    </div>
  );
}
