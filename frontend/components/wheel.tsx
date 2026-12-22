"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { rupees } from "@/lib/format";
import { useShop } from "@/lib/shop";
import type { Suggestions } from "@/lib/types";
import { allergenText, Quantity } from "./dish";
import { Icon } from "./icons";
import { Spice, VegMark } from "./marks";
import { Plate } from "./plate";

type Dish = Suggestions["dishes"][number];

const wrap = (n: number, size: number) => ((n % size) + size) % size;

/**
 * The suggested dishes ride on a wheel behind the table. Turning it brings the next one to the
 * front, and the big plate turns with it. `turn` only counts up or down, so the wheel never has to
 * run backwards to get from the last dish to the first.
 */
export function Wheel({ dishes }: { dishes: Dish[] }) {
  const { cart, add, busy } = useShop();
  const [{ turn, way }, setState] = useState({ turn: 0, way: 1 });
  const from = useRef<number | null>(null);
  const move = (by: number) => {
    if (by && dishes.length > 1) {
      setState((now) => ({ turn: now.turn + by, way: by > 0 ? 1 : -1 }));
    }
  };
  const at = (slot: number) => dishes[wrap(slot, dishes.length)]!;
  const dish = at(turn);
  const inCart = cart?.items.find((item) => item.dish_id === dish.dish_id)?.quantity;
  const slots = dishes.length > 1 ? [-3, -2, -1, 0, 1, 2, 3] : [];

  return (
    <div
      role="group"
      aria-roledescription="carousel"
      aria-label="Suggested dishes"
      className="relative touch-pan-y select-none"
      onPointerDown={(e) => {
        from.current = e.clientX;
      }}
      onPointerUp={(e) => {
        const moved = from.current === null ? 0 : e.clientX - from.current;
        from.current = null;
        if (Math.abs(moved) > 45) move(moved < 0 ? 1 : -1);
      }}
    >
      {/* The wheel. Its centre is far below the plate, so the cards rise and fall along an arc. */}
      <div
        aria-hidden
        className="absolute top-[46%] left-1/2 [--r:calc(var(--plate)*1.95)] sm:[--r:calc(var(--plate)*2.3)]"
      >
        {slots.map((offset) => {
          const slot = turn + offset;
          return (
            <button
              key={slot}
              type="button"
              tabIndex={-1}
              onClick={() => move(offset)}
              className="absolute top-0 left-0 origin-[50%_var(--r)] -translate-x-1/2 -translate-y-1/2 transition-[rotate,opacity] duration-900 ease-swing"
              style={{
                rotate: `${offset * 21}deg`,
                opacity: offset === 0 || Math.abs(offset) === 3 ? 0 : 1,
              }}
            >
              <span className="turns block w-[calc(var(--plate)*0.47)] rounded-[22%] bg-tofu p-[11%] transition-transform duration-300 hover:-translate-y-2">
                <Plate name={at(slot).name} className="plate" />
              </span>
            </button>
          );
        })}
      </div>

      <div className="relative mx-auto w-(--plate)">
        <div
          className="relative aspect-square transition-[rotate] duration-900 ease-swing"
          style={{ rotate: `${turn * 72}deg` }}
        >
          {[-1, 0, 1].map((offset) => (
            <div
              key={turn + offset}
              className="absolute inset-0 transition-opacity duration-500"
              style={{ opacity: offset === 0 ? 1 : 0, rotate: `${(turn + offset) * -72}deg` }}
            >
              <Plate name={at(turn + offset).name} />
            </div>
          ))}
        </div>
      </div>

      <div
        key={turn}
        className="slide relative mx-auto -mt-9 flex w-fit max-w-full flex-col items-center px-14 text-center"
        style={{ "--way": way } as React.CSSProperties}
      >
        {inCart ? (
          <span className="rounded-full bg-tofu text-matcha [--ink:#023820]">
            <Quantity dishId={dish.dish_id} name={dish.name} value={inCart} />
          </span>
        ) : (
          <button
            type="button"
            className="condensed flex h-12 items-center gap-3 rounded-full bg-tofu pr-1.5 pl-5 text-2xl text-matcha transition-colors hover:bg-yolk"
            disabled={busy}
            aria-label={`${dish.preorder ? "Pre-order" : "Add"} ${dish.name}`}
            onClick={() => void add(dish.dish_id)}
          >
            <span className="pt-1 tabular-nums">{rupees(dish.price)}</span>
            <span className="grid size-9 place-items-center rounded-full bg-matcha text-tofu">
              <Icon name="plus" className="size-5" />
            </span>
          </button>
        )}
        <p
          aria-live="polite"
          className="mt-3 font-display text-2xl leading-tight font-bold tracking-tight"
        >
          {dish.name}
        </p>
        <p className="mt-2 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 rounded-2xl bg-tofu px-4 py-1.5 text-base font-semibold text-matcha [--line:#02382029]">
          <VegMark type={dish.veg_type} />
          <Link
            href={`/restaurants/${dish.restaurant_id}`}
            className="underline underline-offset-4"
          >
            {dish.restaurant_name}
          </Link>
          <span>{dish.preorder ? "Closed now, pre-order" : `${dish.eta_minutes} min`}</span>
          <Spice level={dish.spice_level} />
          <span>{allergenText(dish)}</span>
        </p>
      </div>

      {dishes.length > 1 && (
        <>
          <Arrow side="left" onClick={() => move(-1)} />
          <Arrow side="right" onClick={() => move(1)} />
        </>
      )}
    </div>
  );
}

function Arrow({ side, onClick }: { side: "left" | "right"; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={side === "left" ? "Previous suggestion" : "Next suggestion"}
      className={`absolute bottom-0 grid size-12 place-items-center rounded-full bg-tofu text-matcha transition-colors hover:bg-yolk ${side === "left" ? "left-0 sm:left-[calc(50%-19rem)]" : "right-0 sm:right-[calc(50%-19rem)]"}`}
      onClick={onClick}
    >
      <Icon name={side} />
    </button>
  );
}
