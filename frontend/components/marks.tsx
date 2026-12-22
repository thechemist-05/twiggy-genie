import type { VegType } from "@/lib/types";

const FOOD = {
  veg: ["Vegetarian", "#1c7a3c"],
  egg: ["Contains egg", "#b7791f"],
  nonveg: ["Non-vegetarian", "#b92e1c"],
} as const;

/** The square-and-dot mark printed on food packets in India. */
export function VegMark({ type }: { type: VegType }) {
  const [label, colour] = FOOD[type];
  return (
    <svg viewBox="0 0 16 16" className="size-4 shrink-0" role="img" aria-label={label}>
      <title>{label}</title>
      <rect
        x="1"
        y="1"
        width="14"
        height="14"
        rx="1.5"
        fill="#fff"
        stroke={colour}
        strokeWidth="2"
      />
      {type === "nonveg" ? (
        <path d="M8 4.2 12 11.4H4Z" fill={colour} />
      ) : (
        <circle cx="8" cy="8" r="3.4" fill={colour} />
      )}
    </svg>
  );
}

export function Spice({ level }: { level: number }) {
  if (level === 0) return <span>Not spicy</span>;
  return (
    <span className="inline-flex items-center gap-1">
      <span className="inline-flex gap-0.5" aria-hidden>
        {[1, 2, 3, 4, 5].map((n) => (
          <span
            key={n}
            className={`h-3 w-1.5 -skew-x-12 rounded-full ${n <= level ? "bg-chilli" : "bg-line"}`}
          />
        ))}
      </span>
      <span className="sr-only">Spice {level} out of 5</span>
    </span>
  );
}

export function Logo({ light = false }: { light?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2 font-display text-xl font-bold">
      <svg viewBox="0 0 32 32" className="size-8" aria-hidden>
        <path
          d="M16 29V9"
          stroke={light ? "#fff" : "#1c5a3c"}
          strokeWidth="2.6"
          strokeLinecap="round"
        />
        <path d="M16 20c-7 0-10-3-10-8 6 0 10 2 10 8Z" fill={light ? "#fff" : "#1c5a3c"} />
        <path d="M16 14c0-6 4-10 11-10 0 7-4 10-11 10Z" fill="#f3b61f" />
      </svg>
      Twiggy Genie
    </span>
  );
}
