# Jurix components (US-03-B-01, T-103)

One set of controls for every page. Import from `@/app/components/ui` instead of writing button,
input or card styles on a page:

```tsx
import { Button, Card, Field, Input } from "@/app/components/ui";
```

## Tokens

The colors, type, spacing and radius scales are CSS variables in `src/app/globals.css`, with a
dark version under `[data-theme="dark"]`. Use them instead of hard-coded values, e.g.
`color: var(--jx-ink-2)`, `padding: var(--jx-space-4)`, `border-radius: var(--jx-radius-md)`.

| Group | Variables |
| --- | --- |
| Color | `--jx-paper` (page), `--jx-surface` (cards), `--jx-sunken`, `--jx-ink`, `--jx-ink-2`, `--jx-ink-3`, `--jx-rule`, `--jx-rule-strong`, `--jx-primary`, `--jx-brass`, `--jx-danger`, `--jx-success`, `--jx-warning` (each with a `-soft` background) |
| Type | `--jx-serif` (headings), `--jx-sans` (text), `--jx-mono`; sizes `--jx-text-xs` to `--jx-text-3xl` |
| Spacing | `--jx-space-1` (0.25rem) to `--jx-space-7` (3rem) |
| Radius | `--jx-radius-sm`, `--jx-radius-md`, `--jx-radius-lg` |
| Width | `--jx-width` (the page), `--jx-width-read` (long text) |

The Sprint 2 variables (`--background`, `--foreground`, `--surface`, `--border`, `--muted`,
`--accent`) still work and now take their values from these.

## Components

| Component | Use |
| --- | --- |
| `Button` | `variant` is `default`, `primary` (the page's main action), `danger` or `ghost`; `small` for rows and toolbars. |
| `ButtonLink` | A link that looks like a button, e.g. "Start research". Same props as `Button` plus `href`. |
| `TextLink` | A link inside text. |
| `Field` | Wraps one `Input`, `Select` or `Textarea` with its label, hint and error. Give the control the same `id`. |
| `Input`, `Select`, `Textarea` | Take every prop of the HTML element. |
| `Checkbox` | A checkbox with its label and optional hint. |
| `Card` | A white box around one group of content. |
| `Badge` | A short status label; `tone` is `neutral`, `brass`, `danger`, `success`, `warning` or `info`. |
| `Callout` | A note or warning above content; same tones except `neutral`. |
| `Table` | `head` is the column names, `rows` the cells. It scrolls inside its own box on a phone. |
| `PageHead` | The page's `h1`, an optional line under it, breadcrumbs and the page's buttons. |
| `Dialog` | A modal with `open`, `onClose`, `title` and `actions`. Tab wraps inside it, Escape closes it, and the focus goes back to the control that opened it. `trapFocus` gives the same Tab wrapping to a box that is not a `<dialog>`. |
| `ConfirmDialog` | A button that opens a dialog to confirm an action; `typeToConfirm` disables the confirm button until the word is typed. |
| `EmptyState` | The sentence shown when a list is empty, with an optional starting action. |
| `Loading` | A spinner and a label, announced to screen readers. |
| `ErrorMessage` | An error box with an optional "Try again" (`onRetry`) and reference. |
| `ErrorText` | One line of error text under a field. |
| `ResearchSteps` | The four research steps (Describe, Review facts, Results, Answer); `current` is the step's index. |
| `AiWritten` | A box with a tag such as "Answer (AI-written)" around text a model wrote. |
| `Stats` | A row of numbers with their labels, for status and report pages. |
| `CopyButton` | Copies `text` as plain text and says "Copied"; if the browser blocks it, the text is shown selected to copy by hand. `disabledLabel` shows a disabled button such as "No sources to copy". |

The header, footer and page container come from the layout (`SiteShell`), so a page renders
only its own content.
