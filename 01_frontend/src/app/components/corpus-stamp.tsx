export type Corpus = {
  source_name: string | null;
  last_refreshed: string | null;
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
  return (
    <p className="text-xs">
      {name && (
        <>
          Source: <span className="font-semibold">{name}</span> ·{" "}
        </>
      )}
      {iso && time ? (
        <>
          Corpus last refreshed on <time dateTime={iso}>{time}</time>
        </>
      ) : (
        "Refresh date unavailable"
      )}
    </p>
  );
}
