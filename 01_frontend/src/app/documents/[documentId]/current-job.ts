import type { JobEnvelope } from "@/lib/documents";

/**
 * The envelope a section kept, or null once it no longer counts: when it is finished and the
 * document names another job. A job started elsewhere (for example by the stage line's
 * "Try again") must lead then. A queued or running envelope always counts, since right after
 * the section's own start the document may still name the older job.
 */
export function currentJob(
  job: JobEnvelope | null,
  documentJobId: string | null | undefined,
) {
  const active = job?.status === "queued" || job?.status === "running";
  if (job && !active && documentJobId && documentJobId !== job.job_id) {
    return null;
  }
  return job;
}
