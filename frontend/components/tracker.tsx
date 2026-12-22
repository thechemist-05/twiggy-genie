import { STATUS_TEXT, time } from "@/lib/format";
import { STAGES, type Order } from "@/lib/types";

const STEP = 76;

/** The order as a growing twig: each stage reached opens a leaf, and delivery opens the last. */
export function Tracker({ order }: { order: Order }) {
  const at = new Map(order.history.map((h) => [h.status, h.at]));
  const cancelled = at.get("CANCELLED");
  const stages = cancelled ? [...STAGES.filter((s) => at.has(s)), "CANCELLED" as const] : STAGES;
  const reached = stages.filter((s) => at.has(s)).length;
  const height = stages.length * STEP;
  const grown = height - reached * STEP + STEP / 2;
  return (
    <section aria-label="Order progress">
      <ol className="relative flex flex-col-reverse" style={{ height }}>
        <svg
          viewBox={`0 0 72 ${height}`}
          width="72"
          height={height}
          className="absolute inset-0"
          aria-hidden
        >
          <path d={`M36 ${height}V${STEP / 2}`} className="stroke-line" strokeWidth="4" />
          <path
            d={`M36 ${height}V${grown}`}
            className={cancelled ? "stroke-soft" : "stroke-leaf"}
            strokeWidth="5"
            strokeLinecap="round"
          />
          {stages.map((stage, i) => {
            const y = height - i * STEP - STEP / 2;
            const side = i % 2 ? 1 : -1;
            const last = stage === "DELIVERED";
            const fill = !at.has(stage)
              ? "fill-page stroke-line"
              : stage === "CANCELLED"
                ? "fill-chilli stroke-chilli"
                : last
                  ? "fill-turmeric stroke-turmeric"
                  : "fill-leaf stroke-leaf";
            return (
              <path
                key={stage}
                d="M0 0C4-20 18-26 32-26 32-10 20 0 0 0Z"
                transform={`translate(36 ${y + 10}) scale(${side} 1)`}
                className={`${fill} transition-colors duration-700`}
                strokeWidth="2"
              />
            );
          })}
        </svg>
        {stages.map((stage) => {
          const when = at.get(stage);
          return (
            <li
              key={stage}
              aria-current={stage === order.status ? "step" : undefined}
              className="flex flex-col justify-center pl-24"
              style={{ height: STEP }}
            >
              <span className={when ? "text-lg font-bold" : "text-soft"}>{STATUS_TEXT[stage]}</span>
              <span className="text-base text-soft">
                {when ? (
                  <time dateTime={when}>{time(when)}</time>
                ) : (
                  <span className="sr-only">Not yet</span>
                )}
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
