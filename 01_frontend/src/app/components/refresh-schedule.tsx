// The line above the runs tables of the two corpus status pages, admin/statute-status and
// admin/case-law-status: the next scheduled refresh and the last successful one (US-03-D, T-132).

// The two dates of the refresh schedule (T-132). Optional, as older APIs lack them.
export type RefreshDates = {
  last_succeeded_at?: string | null; // when the newest succeeded refresh finished; null if none
  next_scheduled_at?: string; // the first of the next month at 08:00 UTC
};

// "December 1, 2026": a date of the refresh schedule, in the reader's own time zone, as the
// runs tables beside it show their times.
function ScheduleDate({ at }: { at: string }) {
  const shown = new Date(at).toLocaleDateString("en-US", {
    year: "numeric",
    month: "long",
    day: "numeric",
  });
  return <time dateTime={at}>{shown}</time>;
}

// The line above the runs table (T-132): when the monthly refresh runs next, and when a refresh
// last succeeded. An older API sends neither field, and the line is then left out.
export function RefreshSchedule({ dates }: { dates: RefreshDates }) {
  if (!dates.next_scheduled_at) return null;
  return (
    <p className="jx-small jx-muted">
      Next scheduled refresh: <ScheduleDate at={dates.next_scheduled_at} />. The refresh runs on
      the first day of each month.{" "}
      {dates.last_succeeded_at ? (
        <>
          Last successful refresh: <ScheduleDate at={dates.last_succeeded_at} />.
        </>
      ) : (
        "No refresh has succeeded yet."
      )}
    </p>
  );
}
