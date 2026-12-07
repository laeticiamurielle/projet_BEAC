import type { Source } from "../api";

export default function Sources({ sources, label }: { sources: Source[]; label: string }) {
  if (!sources.length) return null;
  return (
    <details className="sources">
      <summary>
        {label} ({sources.length})
      </summary>
      <ul>
        {sources.map((s, i) => (
          <li key={i}>
            <strong>
              {s.url ? (
                <a href={s.url} target="_blank" rel="noopener noreferrer">
                  {s.title}
                </a>
              ) : (
                s.title
              )}
              {s.page ? `, p. ${s.page}` : ""}
            </strong>
            <p>{s.excerpt}…</p>
          </li>
        ))}
      </ul>
    </details>
  );
}
