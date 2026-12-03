// Text split into one span per character, inside one clipping span per word, so a scroll scene can
// raise the characters into view one after another. A screen reader gets the plain text instead.
export function Split({ text }: { text: string }) {
  return (
    <>
      <span className="lp-sr">{text}</span>
      <span aria-hidden="true">
        {text.split(" ").map((word, wordIndex) => (
          <span key={wordIndex}>
            <span className="lp-word">
              {[...word].map((character, characterIndex) => (
                <span key={characterIndex} className="lp-char">
                  {character}
                </span>
              ))}
            </span>{" "}
          </span>
        ))}
      </span>
    </>
  );
}
