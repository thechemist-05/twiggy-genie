/** An empty plate turns while something is fetched. */
export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="flex items-center gap-3 py-10 text-soft">
      <svg viewBox="0 0 40 40" className="size-9 animate-[spin_2.400s_linear_infinite]" aria-hidden>
        <circle cx="20" cy="20" r="19" className="fill-ember" />
        <circle
          cx="20"
          cy="20"
          r="15.500"
          fill="none"
          className="stroke-cream"
          strokeWidth="2.500"
          strokeDasharray="3 3.090"
        />
        <circle cx="20" cy="20" r="11.500" className="fill-cream" />
      </svg>
      Loading {what}…
    </p>
  );
}

export function Failed({ text, retry }: { text: string; retry?: () => void }) {
  return (
    <div role="alert" className="my-4 border-l-8 border-ember bg-paper py-4 pr-4 pl-5">
      <p className="font-semibold">{text}</p>
      {retry && (
        <button type="button" className="button-main small mt-3" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}
