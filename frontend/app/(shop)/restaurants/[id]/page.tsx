"use client";

import Link from "next/link";
import { use } from "react";
import { DishRow } from "@/components/dish";
import { Icon } from "@/components/icons";
import { Plate } from "@/components/plate";
import { Stage } from "@/components/stage";
import { Failed, Loading } from "@/components/states";
import type { Menu } from "@/lib/types";
import { useLoad } from "@/lib/use-load";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, error, retry } = useLoad<Menu>(`/restaurants/${encodeURIComponent(id)}/menu`);
  if (error || !data) {
    return (
      <Stage tone="ember" title="Menu">
        <div className="mt-6 rounded-3xl bg-page px-6 py-2 text-ink">
          {error ? <Failed text={error} retry={retry} /> : <Loading what="the menu" />}
        </div>
      </Stage>
    );
  }
  const { restaurant: r, dishes } = data;
  const fits = dishes.filter((d) => d.suitable_for_you);
  const others = dishes.filter((d) => !d.suitable_for_you);
  const closed = r.accepting_orders || r.taking_preorders ? null : "Closed right now.";
  const [first, second] = (fits.length ? fits : dishes).toSorted((a, b) => b.rating - a.rating);
  return (
    <>
      <Stage
        tone="ember"
        title={r.name}
        art={
          <div aria-hidden className="absolute inset-y-0 right-0 w-[44%]">
            {first && (
              <Plate
                name={first.name}
                className="plate turns absolute -right-12 -bottom-14 w-40 sm:top-16 sm:right-[-5%] sm:bottom-auto sm:w-[clamp(15rem,28vw,26rem)]"
              />
            )}
            {second && (
              <Plate
                name={second.name}
                className="plate turns absolute right-[58%] bottom-[-18%] hidden w-[clamp(9rem,15vw,14rem)] bar:block"
              />
            )}
          </div>
        }
      >
        <ul className="mt-5 flex max-w-xl flex-wrap gap-2 sm:max-w-[52%]">
          <li className="chip">{r.cuisine}</li>
          <li className="chip">Rated {r.rating.toFixed(1)}</li>
          <li className="chip">{r.distance_km} km away</li>
          <li className="chip">Open {r.open_hours}</li>
        </ul>
        {r.closed_reason && (
          <p className="mt-4 w-fit rounded-2xl bg-matcha px-5 py-3 font-semibold text-tofu">
            {r.closed_reason}
            {r.taking_preorders &&
              " You can still order: choose a delivery time at checkout and it will be scheduled."}
          </p>
        )}
        <Link
          href="/#restaurants"
          className="mt-8 inline-flex items-center gap-2 text-xl font-bold decoration-2 underline-offset-4 hover:underline"
        >
          <Icon name="left" /> All restaurants
        </Link>
      </Stage>
      <div className="px-3 pt-12 sm:px-8 bar:px-12">
        <h2 className="text-4xl">Dishes for you</h2>
        {fits.length === 0 && (
          <p className="mt-3">Nothing on this menu fits your diet and allergies.</p>
        )}
        <ul className="mt-3 grid gap-x-12 bar:grid-cols-2">
          {fits.map((dish) => (
            <DishRow key={dish.dish_id} dish={dish} blocked={closed} later={r.taking_preorders} />
          ))}
        </ul>
        {others.length > 0 && (
          <>
            <h2 className="mt-14 text-4xl">Not for you</h2>
            <p className="mt-2 text-soft">
              These do not match the diet or allergies in your{" "}
              <Link href="/settings" className="link">
                settings
              </Link>
              .
            </p>
            <ul className="mt-3 grid gap-x-12 bar:grid-cols-2">
              {others.map((dish) => (
                <DishRow
                  key={dish.dish_id}
                  dish={dish}
                  blocked={dish.conflicts.map((c) => c.message).join(" ")}
                />
              ))}
            </ul>
          </>
        )}
      </div>
    </>
  );
}
