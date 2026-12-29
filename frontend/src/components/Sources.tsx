import { sourceLink, type Source } from "../api";
import { T, type Lang } from "../i18n";

/** Textes officiels d'une réponse, numérotés comme les renvois [1], [2] de celle-ci. */
export default function Sources(props: { sources: Source[]; lang: Lang; answered: boolean }) {
  const { sources, answered } = props;
  const t = T[props.lang];
  if (!sources.length) return null;
  return (
    <details className="sources">
      <summary>
        {answered ? t.sources : t.nearSources} ({sources.length})
      </summary>
      <ol>
        {sources.map((s, i) => {
          const link = sourceLink(s);
          return (
            <li key={i}>
              <strong>
                {s.title}
                {s.article ? `, ${t.article} ${s.article}` : ""}
                {s.page ? `, p. ${s.page}` : ""}
              </strong>
              {link && (
                <a href={link} target="_blank" rel="noopener noreferrer">
                  {t.openSource}
                </a>
              )}
              <p>
                {s.excerpt}
                {s.complete ? "" : " […]"}
              </p>
            </li>
          );
        })}
      </ol>
    </details>
  );
}
