# Sample contracts for the clause-explanation measurements (US-03-E, T-71)

Five documents, read by `tests/test_clause_explanation.py` and by the measurement command
`python -m app.services.clause_explanation <file>` (run from `02_backend`). The two synthetic ones
were written for these tests with Claude Code and name no real party; the three public ones were
fetched on 2026-10-22 and are kept as text so that the splitter and the prompt are measured on
real contracts.

| File | Source | Licence | Size of the download | SHA-256 of the download |
| --- | --- | --- | --- | --- |
| `synthetic-lease.txt` | written for these tests | the team's | | |
| `synthetic-terms-of-service.txt` | written for these tests | the team's | | |
| `github-terms-of-service.md` | `github.com/github/site-policy`, file `Policies/github-terms/github-terms-of-service.md`, blob `1312224e6c0338e627f37644b697ce415d747886` | CC0 1.0 (the repository's `LICENSE.md`) | 49,630 bytes | `b99f61303568322df9cd36b94e7293c71cc16fb06f8035837d4c44af895874cf` |
| `wordpress-com-terms-of-service.md` | `github.com/Automattic/legalmattic`, file `Terms of Service/WordPress.com/EN-Terms-of-Service.md`, blob `fc92329213c25d91dbe31d17de771fc3343691ad` | © Automattic Inc., CC BY-SA 4.0 (the repository's `LICENSE.txt`); this copy stays under CC BY-SA 4.0 | 77,866 bytes | `804a2aa001948f0400497c80c90848605423b41d893d343ad9602eaeb106d04e` |
| `hud-model-lease.txt` | `https://www.hud.gov/sites/dfiles/OCHCO/documents/90105a.pdf`: form HUD-90105a (12/2007), "Model Lease for Subsidized Programs", OMB approval 2502-0204 | a work of the United States government, public domain | 266,465 bytes (the PDF) | `ae735de3c9619a2bb7f2431db1d06e2476468d627e82232fe463815b08b78754` |

Changes made to the public documents:

- `github-terms-of-service.md`: the YAML front matter and the three `markdownlint` comment lines at
  the top were removed; one contact address (written twice on one line) was replaced with
  `contact@example.com`. Nothing else was changed.
- `wordpress-com-terms-of-service.md`: one contact address was replaced with `contact@example.com`.
  Nothing else was changed.
- `hud-model-lease.txt`: the text layer of the PDF, extracted with `pdftotext -layout -enc UTF-8`,
  with the page footer lines removed ("Page n of 15", "form HUD-90105a", "ref. HB 4350.3",
  "OMB Approval No.", "(Exp. 06/30/2017)"). The PDF itself is not in the repository. Paragraph 10
  ("Maintenance") carries no number in the text layer, so a split by numbering joins it to
  paragraph 9; the form's blank lines for names and dates are kept as underscores.
