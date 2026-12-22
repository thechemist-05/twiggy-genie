import { STATUS_TEXT, time } from "@/lib/format";
import { STAGES, type Order } from "@/lib/types";
import { Plate } from "./plate";

/*
 * The five stations stand on the arc of a circle, evenly spaced from left to right. All lengths are
 * hundredths of the drawing's width, which the plate shares through `cqw`.
 */
const RADIUS = 80;
const TOP = 9;
const angle = (station: number) => (Math.asin((station - 2) / 4) * 180) / Math.PI;
const point = (station: number) => {
  const x = 10 + station * 20;
  return [x, TOP + RADIUS - Math.sqrt(RADIUS ** 2 - (x - 50) ** 2)] as const;
};
const arc = (to: number) =>
  `M${point(0).join(" ")}A${RADIUS} ${RADIUS} 0 0 1 ${point(to).join(" ")}`;

/** The order as a plate carried along the table, one station for each stage it has reached. */
export function Tracker({ order }: { order: Order }) {
  const at = new Map(order.history.map((h) => [h.status, h.at]));
  const cancelled = at.has("CANCELLED");
  const reached = STAGES.filter((s) => at.has(s));
  const here = Math.max(0, reached.length - 1);
  const listed = cancelled ? [...reached, "CANCELLED" as const] : STAGES;
  return (
    <section aria-label="Order progress" className="mx-auto mt-8 max-w-6xl bar:-mt-14">
      <div aria-hidden className="@container relative">
        <svg viewBox="0 0 100 29" fill="none" className="block w-full">
          <path d={arc(4)} className="stroke-line" strokeWidth="0.7" strokeDasharray="0.7 1.4" />
          {here > 0 && <path d={arc(here)} className="stroke-ember" strokeWidth="1.1" />}
          {STAGES.map((stage, i) => (
            <circle
              key={stage}
              cx={point(i)[0]}
              cy={point(i)[1]}
              r="1.7"
              strokeWidth="0.6"
              className={
                i <= here ? "fill-ember stroke-ember" : "fill-(--stage) stroke-(--stage-ink)"
              }
            />
          ))}
        </svg>
        <div
          className={`absolute top-[9cqw] left-1/2 h-[80cqw] w-0 origin-bottom transition-[rotate] duration-1500 ease-swing ${cancelled ? "opacity-50" : ""}`}
          style={{ rotate: `${angle(here)}deg` }}
        >
          <div className="turns w-[16cqw] -translate-1/2">
            <Plate name={order.items[0]?.name ?? ""} className="plate" />
          </div>
        </div>
      </div>
      <ol className="mt-5 sm:grid sm:grid-cols-5 sm:text-center">
        {listed.map((stage) => {
          const when = at.get(stage);
          return (
            <li
              key={stage}
              aria-current={stage === order.status ? "step" : undefined}
              className="flex items-baseline justify-between gap-4 border-t-2 border-line py-2.5 sm:block sm:border-0 sm:px-2 sm:py-0"
            >
              <span
                className={`text-xl leading-tight ${stage === order.status ? "font-bold text-yolk" : when ? "font-bold" : "text-soft"}`}
              >
                {STATUS_TEXT[stage]}
              </span>
              <span className="block tabular-nums">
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
