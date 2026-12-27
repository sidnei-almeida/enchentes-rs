import { useLayoutEffect, useRef } from "react";

const LASTS = 1700;
/** Marks the board as fresh for a moment, each time that what it is about changes: the whole screen, or only the part that was asked for. The movements in globals.css run only inside a fresh board: a new reading, a film that plays or a row that changes place never move anything. */
export function useFresh(screen: string, part: string) {
  const board = useRef<HTMLElement>(null), was = useRef<string | null>(null);
  useLayoutEffect(() => {
    const at = board.current!;
    // The server sends the first screen already fresh. Later on the mark is taken away and put back, so that what stayed starts again too.
    if (was.current !== null) { const kind = was.current === screen ? "part" : "screen"; delete at.dataset.fresh; void at.offsetWidth; at.dataset.fresh = kind; }
    was.current = screen;
    const end = setTimeout(() => { delete at.dataset.fresh; }, LASTS);
    return () => clearTimeout(end);
  }, [screen, part]);
  return board;
}
