import type { ReactNode } from "react";

interface RichProps {
  /** One part is marked with <a> and </a>. */
  text: string;
  /** Draws the marked part, usually as a link. */
  children: (marked: string) => ReactNode;
}

/** A sentence with a link inside: languages put it in different places. */
export function Rich({ text, children }: RichProps) {
  const [before, marked = "", after] = text.split(/<\/?a>/);
  return (
    <>
      {before}
      {children(marked)}
      {after}
    </>
  );
}
