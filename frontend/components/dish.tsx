"use client";

import type { ReactNode } from "react";
import { allergenName, rupees } from "@/lib/format";
import { setQuantity, useShop } from "@/lib/shop";
import type { Dish } from "@/lib/types";
import { Icon } from "./icons";
import { Spice, VegMark } from "./marks";
import { Plate } from "./plate";

export function Quantity({ dishId, name, value }: { dishId: string; name: string; value: number }) {
  const { change, busy } = useShop();
  const step =
    "grid size-10 place-items-center rounded-full transition-colors hover:bg-yolk hover:text-matcha disabled:opacity-50";
  return (
    <span className="inline-flex shrink-0 items-center rounded-full border-2 border-ink">
      <button
        type="button"
        className={step}
        disabled={busy}
        aria-label={value === 1 ? `Remove ${name}` : `One less ${name}`}
        onClick={() => void change(() => setQuantity(dishId, value - 1))}
      >
        <Icon name={value === 1 ? "bin" : "minus"} className="size-5" />
      </button>
      <span
        key={value}
        className="bump min-w-6 text-center text-xl font-bold tabular-nums"
        role="img"
        aria-label={`${value} in cart`}
      >
        {value}
      </span>
      <button
        type="button"
        className={step}
        disabled={busy}
        aria-label={`One more ${name}`}
        onClick={() => void change(() => setQuantity(dishId, value + 1))}
      >
        <Icon name="plus" className="size-5" />
      </button>
    </span>
  );
}

/** Add, or change how many. The quantity shown is the backend's. */
export function AddDish(props: { dish: Dish; small?: boolean; later?: boolean }) {
  const { dish, small = false, later = false } = props; // `later`: the restaurant is closed now
  const verb = later ? "Pre-order" : "Add";
  const { cart, add, busy } = useShop();
  const inCart = cart?.items.find((item) => item.dish_id === dish.dish_id)?.quantity;
  if (inCart) return <Quantity dishId={dish.dish_id} name={dish.name} value={inCart} />;
  return (
    <button
      type="button"
      className={`button-main shrink-0 ${small ? "small" : ""}`}
      disabled={busy}
      aria-label={`${verb} ${dish.name}`}
      onClick={() => void add(dish.dish_id)}
    >
      {verb}
    </button>
  );
}

export function allergenText(dish: Dish) {
  if (!dish.allergens_known) return "Allergens not listed";
  return dish.allergens.length
    ? `Contains ${dish.allergens.map(allergenName).join(", ")}`
    : "None of the 7 listed allergens";
}

interface Props {
  dish: Dish;
  from?: ReactNode;
  /** Why it cannot be added, in the backend's words. */
  blocked?: string | null;
  later?: boolean;
}

/** One dish on a menu. */
export function DishRow({ dish, from, blocked, later }: Props) {
  const why = blocked ?? (dish.available ? null : "Not available right now.");
  return (
    <li className="turns settle grid grid-cols-[4.5rem_minmax(0,1fr)_auto] items-center gap-x-4 border-b-2 border-line py-4 sm:grid-cols-[6rem_minmax(0,1fr)_auto]">
      <Plate name={dish.name} className={`plate w-full ${why ? "opacity-45 saturate-50" : ""}`} />
      <div className="min-w-0">
        <p className="flex items-start gap-2 text-xl leading-tight font-bold">
          <span className="mt-1">
            <VegMark type={dish.veg_type} />
          </span>
          {dish.name}
        </p>
        <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-base text-soft">
          {from}
          <Spice level={dish.spice_level} />
          <span>Rated {dish.rating.toFixed(1)}</span>
          <span>{allergenText(dish)}</span>
        </p>
        {why && <p className="mt-1 text-base font-semibold text-hot">{why}</p>}
      </div>
      <div className="flex flex-col items-end gap-2">
        <span className="text-xl font-bold tabular-nums">{rupees(dish.price)}</span>
        {!why && <AddDish dish={dish} small later={later} />}
      </div>
    </li>
  );
}
