"use client";

import Link from "next/link";
import { use } from "react";
import { DishRow } from "@/components/dish-row";
import { Failed, Loading } from "@/components/states";
import { useLoad } from "@/lib/use-load";
import type { Menu } from "@/lib/types";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, error, retry } = useLoad<Menu>(`/restaurants/${encodeURIComponent(id)}/menu`);
  if (error) return <Failed text={error} retry={retry} />;
  if (!data) return <Loading what="the menu" />;
  const { restaurant: r, dishes } = data;
  const fits = dishes.filter((d) => d.suitable_for_you);
  const others = dishes.filter((d) => !d.suitable_for_you);
  const closed = r.accepting_orders ? null : "Closed right now.";
  return (
    <>
      <Link href="/" className="text-leaf underline underline-offset-2">
        All restaurants
      </Link>
      <h1 className="mt-2 text-3xl font-bold sm:text-4xl">{r.name}</h1>
      <p className="mt-1 text-soft">
        {r.cuisine} in {r.city}. Rated {r.rating.toFixed(1)}, {r.distance_km} km away, open{" "}
        {r.open_hours}.
      </p>
      {r.closed_reason && (
        <p className="mt-3 rounded-lg bg-chilli-tint p-3 font-semibold text-chilli">
          {r.closed_reason}
        </p>
      )}
      <h2 className="mt-6 text-2xl font-bold">Dishes for you</h2>
      {fits.length === 0 && (
        <p className="mt-1">Nothing on this menu fits your diet and allergies.</p>
      )}
      <ul className="divide-y divide-line">
        {fits.map((dish) => (
          <DishRow key={dish.dish_id} dish={dish} blocked={closed} />
        ))}
      </ul>
      {others.length > 0 && (
        <>
          <h2 className="mt-8 text-2xl font-bold">Not for you</h2>
          <p className="text-soft">These do not match the diet or allergies in your settings.</p>
          <ul className="divide-y divide-line">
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
    </>
  );
}
