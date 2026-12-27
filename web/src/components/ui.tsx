"use client";

import { useEffect, useRef, useState } from "react";

/** The size of a box, and how many pixels there are in one sixteenth of a rem: drawings grow with the screen like the text does. */
export function useSize<T extends HTMLElement>(): [React.RefObject<T | null>, { width: number; height: number; unit: number }] {
  const ref = useRef<T>(null), [size, setSize] = useState({ width: 0, height: 0, unit: 1 });
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([entry]) => setSize({ width: Math.floor(entry.contentRect.width), height: Math.floor(entry.contentRect.height), unit: parseFloat(getComputedStyle(document.documentElement).fontSize) / 16 }));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, size];
}

/** A list that scrolls with a bar of our own, the same in every browser. */
export function Scroll({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  const view = useRef<HTMLDivElement>(null), bar = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const v = view.current!, b = bar.current!;
    const set = () => { const all = v.scrollHeight, seen = v.clientHeight; b.toggleAttribute("data-on", all > seen + 2); b.style.setProperty("--from", `${(v.scrollTop / all) * 100}%`); b.style.setProperty("--size", `${(seen / all) * 100}%`); };
    const sizes = new ResizeObserver(set);
    v.addEventListener("scroll", set, { passive: true }); sizes.observe(v); for (const child of v.children) sizes.observe(child);
    set();
    return () => { v.removeEventListener("scroll", set); sizes.disconnect(); };
  });
  const follow = (e: React.PointerEvent) => { const v = view.current!, r = bar.current!.getBoundingClientRect(); v.scrollTop = ((e.clientY - r.top) / r.height) * v.scrollHeight - v.clientHeight / 2; };
  return (
    <div className={`scroll ${className}`}>
      <div className="view" ref={view}>{children}</div>
      <div className="bar" ref={bar} aria-hidden onPointerDown={(e) => { e.preventDefault(); e.currentTarget.setPointerCapture(e.pointerId); follow(e); }} onPointerMove={(e) => { if (e.buttons) follow(e); }} />
    </div>
  );
}

/** Keeps labels at least `gap` apart, moving each one as little as it can, inside [0, end]. */
export function spread<T extends { y: number }>(labels: T[], gap: number, end: number): (T & { at: number })[] {
  const out = [...labels].sort((a, b) => a.y - b.y).map((l) => ({ ...l, at: l.y }));
  for (let i = 1; i < out.length; i++) out[i].at = Math.max(out[i].at, out[i - 1].at + gap);
  for (let i = out.length - 1, most = end; i >= 0; i--, most = out[i + 1].at - gap) out[i].at = Math.min(out[i].at, most);
  return out;
}

/** A piece of the board: a title and one thing told. Hairlines part them, not boxes. */
export const Card = ({ title, note, wide, className = "", children }: { title?: string; note?: React.ReactNode; wide?: boolean; className?: string; children: React.ReactNode }) => <section className={`card ${wide ? "wide" : ""} ${className}`}>{title && <h3>{title}{note && <small>{note}</small>}</h3>}{children}</section>;

export const Fact = ({ label, children, note, big }: { label: string; children: React.ReactNode; note?: React.ReactNode; big?: boolean }) => <div className={`fact ${big ? "big" : ""}`}><dt>{label}</dt><dd>{children}</dd>{note && <p>{note}</p>}</div>;
