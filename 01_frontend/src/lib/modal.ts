// Escape closes one layer at a time. While a modal <dialog> is open the key belongs to it, so a
// popup under it that also listens for Escape on the document (the citation popover, a pinned
// glossary tooltip, the phone menu, the research menu) lets the key pass. A popup inside the
// dialog still closes.
// Two cases tell that a dialog has the key:
// - The shared Dialog handles Escape itself and marks the key handled (preventDefault). By the
//   time the key reaches the document that dialog is already gone from the page, so the mark is
//   the only sign of it.
// - A dialog that closes through the browser's own cancel is still open at that moment.
export function escapeBelongsToDialog(event: KeyboardEvent, popup: Element | null): boolean {
  if (event.defaultPrevented) return true;
  const dialog = document.querySelector("dialog[open]");
  return dialog !== null && !(popup !== null && dialog.contains(popup));
}
