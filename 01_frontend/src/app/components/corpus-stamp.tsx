export type Corpus = {
  source_name: string | null;
  last_refreshed: string | null;
};

function formatDay(iso: string): string | null {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  // UTC so the day shown doesn't shift with the reader's timezone.
  return date.toLocaleDateString("en-US", {
    dateStyle: "medium",
    timeZone: "UTC",
  });
}

export function CorpusStamp({ corpus }: { corpus?: Corpus | null }) {
  const name = corpus?.source_name ?? null;
  const iso = corpus?.last_refreshed ?? null;
  const day = iso ? formatDay(iso) : null;
  return (
    <p className="text-xs">
      {name && (
        <>
          Source: <span className="font-semibold">{name}</span> ·{" "}
        </>
      )}
      {iso && day ? (
        <>
          Corpus last refreshed <time dateTime={iso}>{day}</time>
        </>
      ) : (
        "Corpus refresh date not recorded"
      )}
    </p>
  );
}
