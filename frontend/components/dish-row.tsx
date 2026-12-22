"use client";

import { allergenName, rupees } from "@/lib/format";
import { setQuantity, useShop } from "@/lib/shop";
import type { Dish } from "@/lib/types";
import { Spice, VegMark } from "./marks";

export function Quantity({ dishId, name, value }: { dishId: string; name: string; value: number }) {
  const { change, busy } = useShop();
  const step = "size-9 text-xl leading-none hover:bg-leaf-tint disabled:opacity-50";
  return (
    <span className="inline-flex shrink-0 items-center overflow-hidden rounded-lg border border-leaf">
      <button
        type="button"
        className={step}
        disabled={busy}
        aria-label={value === 1 ? `Remove ${name}` : `One less ${name}`}
        onClick={() => void change(() => setQuantity(dishId, value - 1))}
      >
        −
      </button>
      <span className="min-w-7 text-center font-semibold" aria-label={`${value} in cart`}>
        {value}
      </span>
      <button
        type="button"
        className={step}
        disabled={busy}
        aria-label={`One more ${name}`}
        onClick={() => void change(() => setQuantity(dishId, value + 1))}
      >
        +
      </button>
    </span>
  );
}

interface Props {
  dish: Dish;
  from?: React.ReactNode;
  /** Why it cannot be added, in the backend's words. */
  blocked?: string | null;
}

export function DishRow({ dish, from, blocked }: Props) {
  const { cart, add, busy } = useShop();
  const inCart = cart?.items.find((item) => item.dish_id === dish.dish_id)?.quantity;
  const why = blocked ?? (dish.available ? null : "Not available right now.");
  const allergens = dish.allergens.map(allergenName).join(", ");
  return (
    <li className="flex items-center gap-3 py-3">
      <div className="min-w-0 flex-1">
        <p className="flex items-baseline">
          <span className="mr-2 self-center">
            <VegMark type={dish.veg_type} />
          </span>
          <span className={`font-semibold ${why ? "text-soft" : ""}`}>{dish.name}</span>
          <span className="leader" aria-hidden />
          <span className="font-semibold tabular-nums">{rupees(dish.price)}</span>
        </p>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-3 pl-6 text-base text-soft">
          {from}
          <Spice level={dish.spice_level} />
          <span>Rated {dish.rating.toFixed(1)}</span>
          <span>
            {!dish.allergens_known
              ? "Allergens not listed"
              : allergens
                ? `Contains ${allergens}`
                : "None of the 7 listed allergens"}
          </span>
        </p>
        {why && <p className="pl-6 text-base text-chilli">{why}</p>}
      </div>
      {inCart ? (
        <Quantity dishId={dish.dish_id} name={dish.name} value={inCart} />
      ) : (
        !why && (
          <button
            type="button"
            className="button-plain min-h-9 shrink-0 border-leaf px-4 text-leaf"
            disabled={busy}
            aria-label={`Add ${dish.name}`}
            onClick={() => void add(dish.dish_id)}
          >
            Add
          </button>
        )
      )}
    </li>
  );
}
