"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/use-load";
import { useShop } from "@/lib/shop";
import {
  CUISINES,
  type Cart,
  type Memory,
  type RestaurantMatch,
  type SearchResult,
  type Suggestions,
} from "@/lib/types";
import { DishRow } from "./dish-row";
import { Failed, Loading } from "./states";

const FILTERS = [
  "query",
  "cuisine",
  "max_price",
  "min_rating",
  "max_eta_minutes",
  "open_only",
  "sort",
];

export function Discover() {
  const params = useSearchParams();
  const chosen = new URLSearchParams([...params].filter(([key, v]) => FILTERS.includes(key) && v));
  return (
    <>
      <AskGenie />
      {chosen.size === 0 && (
        <>
          <Usuals />
          <Suggested />
        </>
      )}
      <Restaurants chosen={chosen} />
    </>
  );
}

function AskGenie() {
  const { profile } = useShop();
  const router = useRouter();
  const [text, setText] = useState("");
  return (
    <section>
      <h1 className="text-3xl font-bold sm:text-4xl">
        What do you feel like{profile?.name ? `, ${profile.name.split(" ")[0]}` : ""}?
      </h1>
      <form
        className="mt-4 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          router.push(text.trim() ? `/genie?say=${encodeURIComponent(text.trim())}` : "/genie");
        }}
      >
        <label className="min-w-0 flex-1">
          <span className="sr-only">Tell Genie what you want to eat</span>
          <input
            className="field min-h-14 text-lg"
            value={text}
            maxLength={1000}
            onChange={(e) => setText(e.target.value)}
            placeholder="Kuch spicy suggest karo"
          />
        </label>
        <button type="submit" className="button-main min-h-14 px-5">
          Ask Genie
        </button>
      </form>
    </section>
  );
}

function Usuals() {
  const { change, busy } = useShop();
  const { data } = useLoad<Memory>("/me/memory");
  if (!data?.usuals.length) return null;
  return (
    <section className="mt-8">
      <h2 className="text-2xl font-bold">Your usual</h2>
      <ul className="mt-2 divide-y divide-line rounded-xl border border-line bg-card px-4">
        {data.usuals.slice(0, 3).map((u) => (
          <li key={u.restaurant_id} className="flex items-center gap-4 py-3">
            <div className="min-w-0 flex-1">
              <p className="font-semibold">Your usual from {u.restaurant_name}?</p>
              <p className="text-base text-soft">
                {u.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}
              </p>
              {u.problems.length > 0 && (
                <p className="text-base text-chilli">{u.problems.join(" ")}</p>
              )}
            </div>
            {u.problems.length === 0 && (
              <button
                type="button"
                className="button-plain shrink-0 border-leaf text-leaf"
                disabled={busy}
                onClick={() =>
                  void change(() => api.post<Cart>(`/me/memory/usuals/${u.restaurant_id}/cart`))
                }
              >
                Add to cart
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

const TITLES: Record<string, string> = {
  breakfast: "Good for breakfast",
  lunch: "Good for lunch",
  "evening snacks": "Evening snacks",
  dinner: "Good for dinner",
  "late night": "Still open, late",
};
const WEATHER = { rain: "Good for a rainy", hot: "Good for a hot", cold: "Good for a cold" };

function Suggested() {
  const { data } = useLoad<Suggestions>("/suggestions");
  if (!data?.dishes.length) return null;
  const { weather, period, city } = data;
  const title = weather?.kind
    ? `${WEATHER[weather.kind]} ${{ "evening snacks": "evening", "late night": "night" }[period] ?? period}`
    : TITLES[period];
  return (
    <section className="mt-8">
      <h2 className="text-2xl font-bold">{title}</h2>
      {weather && (
        <p className="text-base text-soft">
          {weather.temperature_c}°C in {city} now. Weather:{" "}
          <a className="underline" href="https://open-meteo.com/" rel="noreferrer" target="_blank">
            {weather.source}
          </a>
        </p>
      )}
      <ul className="mt-2 divide-y divide-line rounded-xl border border-line bg-card px-4">
        {data.dishes.map((dish) => (
          <DishRow
            key={dish.dish_id}
            dish={dish}
            from={<FromRestaurant id={dish.restaurant_id} name={dish.restaurant_name} />}
          />
        ))}
      </ul>
    </section>
  );
}

function FromRestaurant({ id, name }: { id: string; name: string }) {
  return (
    <Link href={`/restaurants/${id}`} className="text-leaf underline underline-offset-2">
      {name}
    </Link>
  );
}

function Restaurants({ chosen }: { chosen: URLSearchParams }) {
  const { profile } = useShop();
  const router = useRouter();
  const query = new URLSearchParams(chosen);
  query.set("limit", "50");
  query.set("dishes_per_restaurant", "3");
  const { data, error, loading, retry } = useLoad<SearchResult>(`/restaurants?${query}`);
  const [text, setText] = useState(chosen.get("query") ?? "");

  function set(name: string, value: string) {
    const next = new URLSearchParams(chosen);
    if (value) next.set(name, value);
    else next.delete(name);
    router.replace(next.size ? `/?${next}` : "/", { scroll: false });
  }
  const select = (name: string, label: string, options: [string, string][]) => (
    <label className="text-base">
      <span className="sr-only">{label}</span>
      <select
        className="field min-h-10 w-auto"
        value={chosen.get(name) ?? ""}
        onChange={(e) => set(name, e.target.value)}
      >
        {options.map(([value, title]) => (
          <option key={value} value={value}>
            {title}
          </option>
        ))}
      </select>
    </label>
  );

  return (
    <section className="mt-10">
      <h2 className="text-2xl font-bold">
        Restaurants{profile ? ` near you in ${profile.city}` : ""}
      </h2>
      <form
        role="search"
        className="mt-3 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          set("query", text.trim());
        }}
      >
        <label className="min-w-0 flex-1">
          <span className="sr-only">Search dishes and restaurants</span>
          <input
            type="search"
            className="field"
            placeholder="Search a dish or a restaurant"
            value={text}
            maxLength={120}
            onChange={(e) => {
              setText(e.target.value);
              if (!e.target.value) set("query", "");
            }}
          />
        </label>
        <button type="submit" className="button-plain">
          Search
        </button>
      </form>
      <div className="mt-3 flex flex-wrap gap-2">
        {select("cuisine", "Cuisine", [
          ["", "All cuisines"],
          ...CUISINES.map((c): [string, string] => [c, c]),
        ])}
        {select("max_price", "Price", [
          ["", "Any price"],
          ["150", "Up to ₹150"],
          ["300", "Up to ₹300"],
          ["500", "Up to ₹500"],
        ])}
        {select("max_eta_minutes", "Delivery time", [
          ["", "Any time"],
          ["30", "Within 30 min"],
          ["45", "Within 45 min"],
          ["60", "Within 1 hour"],
        ])}
        {select("min_rating", "Restaurant rating", [
          ["", "Any rating"],
          ["4", "Rated 4 and up"],
          ["4.5", "Rated 4.5 and up"],
        ])}
        {select("open_only", "Open or closed", [
          ["", "Open now"],
          ["false", "Open and closed"],
        ])}
        {select("sort", "Order of the list", [
          ["", "Best match"],
          ["rating", "Highest rated"],
          ["eta", "Fastest"],
          ["price", "Lowest price"],
        ])}
      </div>
      {error && <Failed text={error} retry={retry} />}
      {!data && loading && <Loading what="restaurants" />}
      {data && (
        <div aria-busy={loading} className={loading ? "opacity-60" : ""}>
          <p role="status" className="mt-4 text-base text-soft">
            {data.total_restaurants === 0
              ? "No restaurant has a dish that fits."
              : `${data.total_restaurants} ${data.total_restaurants === 1 ? "restaurant has" : "restaurants have"} dishes that fit your diet and allergies.`}
          </p>
          {data.total_restaurants === 0 && (
            <ul className="mt-2 space-y-1">
              {data.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
              {chosen.size > 0 && (
                <li>
                  <Link href="/" className="font-semibold text-leaf underline" scroll={false}>
                    Clear the filters
                  </Link>
                </li>
              )}
            </ul>
          )}
          <ul className="mt-2 space-y-4">
            {data.restaurants.map((r) => (
              <Restaurant key={r.restaurant_id} of={r} />
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function Restaurant({ of: r }: { of: RestaurantMatch }) {
  const fastest = Math.min(...r.dishes.map((d) => d.eta_minutes));
  return (
    <li className="rounded-xl border border-line bg-card px-4 pb-1 pt-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h3 className="text-xl font-bold">
          <Link href={`/restaurants/${r.restaurant_id}`} className="hover:underline">
            {r.name}
          </Link>
        </h3>
        <p className="text-base text-soft">
          Rated {r.rating.toFixed(1)}, {r.distance_km} km
          {r.accepting_orders && Number.isFinite(fastest) && `, from ${fastest} min`}
        </p>
      </div>
      <p className="text-base text-soft">
        {r.cuisine}, open {r.open_hours}
      </p>
      {!r.accepting_orders && <p className="text-base text-chilli">{r.closed_reason}</p>}
      <ul className="mt-1 divide-y divide-line">
        {r.dishes.map((dish) => (
          <DishRow
            key={dish.dish_id}
            dish={dish}
            blocked={r.accepting_orders ? null : "Closed right now."}
          />
        ))}
      </ul>
      <Link
        href={`/restaurants/${r.restaurant_id}`}
        className="block border-t border-line py-3 font-semibold text-leaf hover:underline"
      >
        See the whole menu
      </Link>
    </li>
  );
}
