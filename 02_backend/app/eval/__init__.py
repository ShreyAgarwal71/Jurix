"""The evaluation of US-07-H (T-90, T-91; 03_documents/05 API Contract.md, section 18).

The command `python -m app.eval` runs the ten retrieval benchmark questions, the eight answer
cases and the two sample contracts of cases.json through the pipeline, stores the run in
app.evaluation_runs and writes a dated Markdown report; the admin page /admin/evaluation reads
the stored runs through GET /admin/evaluation (app/routers/evaluation.py).

The parts: __main__.py (the command), run.py (the run itself), readability.py (the
Flesch-Kincaid grade), report.py (the Markdown), git_info.py (the commit a run was made on, and
how far the app has moved since), compare.py (a run against the previous one) and runs.py (what
the two admin routes read).
"""
