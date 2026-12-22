import type { ReactNode } from "react";

export type Tone = "matcha" | "ember" | "yolk" | "paper";

/** Letters rise into the line one after another. Screen readers get the whole text at once. */
export function Rise({ text }: { text: string }) {
  let i = 0;
  return text.split(" ").map((word, w) => (
    <span key={w} aria-hidden>
      {w > 0 && " "}
      <span className="-mx-[0.06em] -mb-[0.22em] inline-block overflow-clip px-[0.06em] pb-[0.22em] whitespace-nowrap">
        {[...word].map((letter, n) => (
          <span key={n} className="letter" style={{ "--i": i++ } as React.CSSProperties}>
            {letter}
          </span>
        ))}
      </span>
    </span>
  ));
}

export function Title({ text, className = "" }: { text: string; className?: string }) {
  return (
    <h1 aria-label={text} className={`text-[clamp(2.4rem,5.2vw,4.4rem)] ${className}`} key={text}>
      <Rise text={text} />
    </h1>
  );
}

/** The coloured panel each page opens on. The toolbar floats over its top edge. */
export function Stage(props: {
  tone: Tone;
  title: string;
  children?: ReactNode;
  art?: ReactNode;
  className?: string;
}) {
  return (
    <section
      data-tone={props.tone}
      className={`stage px-5 pt-28 pb-7 sm:px-8 bar:px-12 bar:pt-36 bar:pb-10 ${props.className ?? ""}`}
    >
      {props.art}
      <div className="relative">
        <Title text={props.title} />
        {props.children}
      </div>
    </section>
  );
}
