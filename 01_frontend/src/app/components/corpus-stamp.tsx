export type Corpus = {
  source_name: string | null;
  last_refreshed: string | null;
  // What the text is current through, as in "release point 119-138 (November 3, 2026)".
  // Optional: a retrieval stored before this field existed has none.
  current_through?: string | null;
};

function formatTime(iso: string): string | null {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  // Shown in the reader's own time zone with its abbreviation, as the admin
  // status pages show run times, so both pages agree.
  return date.toLocaleString(undefined, { timeZoneName: "short" });
}

export function CorpusStamp({ corpus }: { corpus?: Corpus | null }) {
  const name = corpus?.source_name ?? null;
  const iso = corpus?.last_refreshed ?? null;
  const time = iso ? formatTime(iso) : null;
  const currentThrough = corpus?.current_through ?? null;
  return (
    <p className="jx-xs jx-muted">
      {name && (
        <>
          Source: <span className="jx-label">{name}</span> ·{" "}
        </>
      )}
      {iso && time ? (
        <>
          Corpus last refreshed on <time dateTime={iso}>{time}</time>
        </>
      ) : (
        "Refresh date unavailable"
      )}
      {currentThrough
        ? ` · Current through ${currentThrough}`
        : " · Current-through date unavailable"}
    </p>
  );
}
