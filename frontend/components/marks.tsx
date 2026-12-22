import type { VegType } from "@/lib/types";

const FOOD = {
  veg: ["Vegetarian", "#1c7a3c"],
  egg: ["Contains egg", "#a86509"],
  nonveg: ["Non-vegetarian", "#b92812"],
} as const;

/** The square-and-dot mark printed on food packets in India. */
export function VegMark({ type }: { type: VegType }) {
  const [label, colour] = FOOD[type];
  return (
    <svg viewBox="0 0 16 16" className="size-4 shrink-0" role="img" aria-label={label}>
      <title>{label}</title>
      <rect x="1" y="1" width="14" height="14" rx="2" fill="#fff" stroke={colour} strokeWidth="2" />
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
    <span className="inline-flex items-center">
      <svg viewBox="0 0 62 14" className="h-3.5 w-auto" aria-hidden>
        {[0, 1, 2, 3, 4].map((n) => (
          <path
            key={n}
            d="M1.500 3.500C3.500 2 6 3 6.500 5.500c.6 3 2 5 4.500 6.500C5.500 13 1 9.500 1.500 3.500ZM3 3 3.500.8"
            transform={`translate(${n * 12.4} 0)`}
            className={n < level ? "fill-ember stroke-ember" : "fill-line stroke-line"}
            strokeWidth="1"
            strokeLinecap="round"
          />
        ))}
      </svg>
      <span className="sr-only">Spice {level} out of 5</span>
    </span>
  );
}

/** The wordmark. A leaf grows where the dot of the "i" would be. */
export function Logo() {
  return (
    <span
      aria-hidden
      className="font-display text-[1.35rem] leading-none sm:text-[1.65rem] font-black tracking-[-0.07em] whitespace-nowrap"
    >
      tw
      <span className="relative inline-block">
        ı
        <svg viewBox="0 0 20 20" className="absolute -top-[0.13em] left-[0.02em] size-[0.52em]">
          <path d="M3 18C1 7 7 1 19 2c0 11-6 17-16 16Z" fill="var(--color-yolk)" />
        </svg>
      </span>
      ggy genie
    </span>
  );
}
