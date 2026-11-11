"""Helpers shared by the ingestion commands and the refresh for their rows in law.corpus_runs."""

# law.corpus_runs.error holds a short reason, not a traceback: enough to say on a status page
# why a run failed, short enough that a long error message cannot fill the table.
MAX_ERROR_CHARS = 500


def describe_error(error: BaseException) -> str:
    """'<class name>: <message>', cut to MAX_ERROR_CHARS, for a failed run's error column.

    The class name stays because some messages mean little alone: a KeyboardInterrupt has none,
    and an OSError's message does not say that the network failed.
    """
    message = str(error)
    described = f"{type(error).__name__}: {message}" if message else type(error).__name__
    return described[:MAX_ERROR_CHARS]
