// Escape closes one layer at a time. While a modal <dialog> is open the key belongs to it, so a
// popup under it that also listens for Escape on the document (the citation popover, a pinned
// glossary tooltip, the phone menu, the research menu) lets the key pass. A popup inside the
// dialog still closes.
export function escapeBelongsToDialog(popup: Element | null): boolean {
  const dialog = document.querySelector("dialog[open]");
  return dialog !== null && !(popup !== null && dialog.contains(popup));
}
