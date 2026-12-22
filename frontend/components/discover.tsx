"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { rupees } from "@/lib/format";
import { useShop } from "@/lib/shop";
import {
  CUISINE_DISH,
  CUISINES,
  type Cart,
  type MatchingDish,
  type Memory,
  type RestaurantMatch,
  type SearchResult,
  type Suggestions,
} from "@/lib/types";
import { useLoad } from "@/lib/use-load";
import { AddDish, allergenText } from "./dish";
import { Icon } from "./icons";
import { Spice, VegMark } from "./marks";
import { Plate } from "./plate";
import { Rise } from "./stage";
import { Failed, Loading } from "./states";
import { Wheel } from "./wheel";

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
      <Table />
      <Usuals />
      <Restaurants chosen={chosen} />
    </>
  );
}

const TITLES: Record<string, string> = {
  breakfast: "Good for breakfast",
  lunch: "Good for lunch",
  "evening snacks": "Good for evening snacks",
  dinner: "Good for dinner",
  "late night": "Still open, late",
};
const WEATHER = { rain: "Good for a rainy", hot: "Good for a hot", cold: "Good for a cold" };
const SHORT: Record<string, string> = { "evening snacks": "evening", "late night": "night" };

/** The opening stage: what suits this hour, on a table, and a place to ask for anything else. */
function Table() {
  const { profile } = useShop();
  const { data } = useLoad<Suggestions>("/suggestions");
  const name = profile?.name?.split(" ")[0];
  const title = `What do you feel like${name ? `, ${name}` : ""}?`;
  const { weather, period, city } = data ?? {};
  const later = data?.dishes[0]?.preorder ?? false;
  const why =
    period &&
    (later
      ? "Restaurants are closed now, so order ahead"
      : weather?.kind
        ? `${WEATHER[weather.kind]} ${SHORT[period] ?? period}`
        : TITLES[period]);

  return (
    <section
      data-tone="matcha"
      className="stage flex [--plate:clamp(13rem,min(36svh,58vw),30rem)] min-h-[calc(100svh-1.5rem)] flex-col px-4 pt-26 pb-28 sm:px-8 bar:pb-8"
    >
      {/* The table the plate stands on. */}
      <div aria-hidden className="absolute inset-0 overflow-hidden">
        <div className="absolute top-[calc(6.500rem+var(--plate)/2)] left-1/2 aspect-square w-[max(150vw,95rem)] -translate-x-1/2 rounded-full bg-ember" />
      </div>
      <div className="relative flex flex-1 flex-col">
        {data && data.dishes.length > 0 ? (
          <Wheel dishes={data.dishes} />
        ) : (
          <div className="mx-auto h-[calc(var(--plate)+8rem)] w-(--plate)">
            {data && <Plate name="Veg Thali" />}
          </div>
        )}
        <div className="my-auto pt-6 text-center">
          <h1
            key={title}
            aria-label={title}
            className="mx-auto max-w-5xl text-[clamp(2.3rem,5.4vw,4.750rem)]"
          >
            <Rise text={title} />
          </h1>
          {why && (
            <p className="mt-2 text-xl font-bold">
              {why}
              {weather && ` · ${weather.temperature_c}°C in ${city}`}
            </p>
          )}
          <Ask />
          {weather && (
            <p className="mt-3">
              <a
                className="chip min-h-7 underline"
                href="https://open-meteo.com/"
                rel="noreferrer"
                target="_blank"
              >
                Weather: {weather.source}
              </a>
            </p>
          )}
        </div>
      </div>
    </section>
  );
}

function Ask() {
  const router = useRouter();
  const [text, setText] = useState("");
  return (
    <form
      className="mx-auto mt-5 flex max-w-2xl rounded-full bg-tofu p-1.5 text-matcha outline-yolk focus-within:outline-4"
      onSubmit={(e) => {
        e.preventDefault();
        router.push(text.trim() ? `/genie?say=${encodeURIComponent(text.trim())}` : "/genie");
      }}
    >
      <label className="min-w-0 flex-1">
        <span className="sr-only">Tell Genie what you want to eat</span>
        <input
          className="h-13 w-full bg-transparent pl-4 text-lg outline-none sm:px-5 sm:text-xl placeholder:text-[#46614f]"
          value={text}
          maxLength={1000}
          onChange={(e) => setText(e.target.value)}
          placeholder="Kuch spicy suggest karo"
        />
      </label>
      <button
        type="submit"
        className="condensed h-13 rounded-full bg-matcha px-5 pt-0.5 sm:px-6 text-xl text-tofu transition-colors hover:bg-yolk hover:text-matcha"
      >
        Ask Genie
      </button>
    </form>
  );
}

function Usuals() {
  const { change, busy } = useShop();
  const { data } = useLoad<Memory>("/me/memory");
  if (!data?.usuals.length) return null;
  return (
    <section className="px-3 pt-14 sm:px-8 bar:px-12">
      <h2 className="text-4xl">Your usual</h2>
      <ul className="relative -mx-3 mt-5 flex snap-x gap-5 overflow-x-auto px-3 pb-3 sm:-mx-8 sm:px-8">
        {data.usuals.slice(0, 5).map((u) => (
          <li
            key={u.restaurant_id}
            className="slip turns flex w-[min(24rem,85vw)] shrink-0 snap-center flex-col px-6"
          >
            <div className="flex items-start justify-between gap-4">
              <p className="text-2xl leading-tight font-bold">
                Your usual from {u.restaurant_name}?
              </p>
              <Plate name={u.items[0]?.name ?? ""} className="plate w-20 shrink-0" />
            </div>
            <p className="mt-2 mb-4 text-soft">
              {u.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}
            </p>
            {u.problems.length > 0 ? (
              <p className="mt-auto font-semibold text-hot">{u.problems.join(" ")}</p>
            ) : (
              <button
                type="button"
                className="button-main small mt-auto w-fit"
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

const CHOICES: [string, string, [string, string][]][] = [
  [
    "max_price",
    "Price",
    [
      ["", "Any price"],
      ["150", "Up to ₹150"],
      ["300", "Up to ₹300"],
      ["500", "Up to ₹500"],
    ],
  ],
  [
    "max_eta_minutes",
    "Delivery time",
    [
      ["", "Any time"],
      ["30", "Within 30 min"],
      ["45", "Within 45 min"],
      ["60", "Within 1 hour"],
    ],
  ],
  [
    "min_rating",
    "Restaurant rating",
    [
      ["", "Any rating"],
      ["4", "Rated 4 and up"],
      ["4.5", "Rated 4.5 and up"],
    ],
  ],
  [
    "open_only",
    "Open or closed",
    [
      ["", "Open and closed"],
      ["true", "Open now"],
    ],
  ],
  [
    "sort",
    "Order of the list",
    [
      ["", "Best match"],
      ["rating", "Highest rated"],
      ["eta", "Fastest"],
      ["price", "Lowest price"],
    ],
  ],
];

function Restaurants({ chosen }: { chosen: URLSearchParams }) {
  const { profile } = useShop();
  const router = useRouter();
  const query = new URLSearchParams(chosen);
  if (!query.has("open_only")) query.set("open_only", "false"); // closed ones take pre-orders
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

  return (
    <section id="restaurants" className="px-3 pt-14 sm:px-8 bar:px-12 bar:pt-20">
      <div className="grid items-end gap-5 bar:grid-cols-[1fr_24rem]">
        <h2 className="text-[clamp(2.2rem,4vw,3.500rem)]">
          Restaurants{profile ? ` near you in ${profile.city}` : ""}
        </h2>
        <form
          role="search"
          className="flex rounded-full border-2 border-ink p-1 focus-within:outline-3 focus-within:outline-yolk"
          onSubmit={(e) => {
            e.preventDefault();
            set("query", text.trim());
          }}
        >
          <label className="min-w-0 flex-1">
            <span className="sr-only">Search dishes and restaurants</span>
            <input
              type="search"
              className="h-11 w-full bg-transparent px-4 outline-none placeholder:text-soft"
              placeholder="A dish or a restaurant"
              value={text}
              maxLength={120}
              onChange={(e) => {
                setText(e.target.value);
                if (!e.target.value) set("query", "");
              }}
            />
          </label>
          <button
            type="submit"
            aria-label="Search"
            className="grid size-11 place-items-center rounded-full bg-act text-act-ink transition-colors hover:bg-(--act-over) hover:text-(--act-over-ink)"
          >
            <Icon name="search" />
          </button>
        </form>
      </div>

      <fieldset className="mt-7 min-w-0">
        <legend className="sr-only">Cuisine</legend>
        <div className="relative -mx-3 flex gap-1 overflow-x-auto px-3 py-1 sm:mx-0 sm:px-0 bar:justify-between">
          {["", ...CUISINES].map((cuisine) => (
            <label
              key={cuisine}
              className="turns relative flex w-26 shrink-0 cursor-pointer flex-col items-center gap-2 rounded-3xl px-1 pt-3 pb-2.5 text-center leading-tight font-semibold transition-colors hover:bg-paper has-checked:bg-yolk has-checked:text-matcha has-focus-visible:outline-3 has-focus-visible:outline-yolk"
            >
              <input
                type="radio"
                name="cuisine"
                className="absolute inset-0 z-1 m-0 size-full cursor-pointer appearance-none rounded-full opacity-0"
                checked={(chosen.get("cuisine") ?? "") === cuisine}
                onChange={() => set("cuisine", cuisine)}
              />
              <Plate
                name={cuisine ? CUISINE_DISH[cuisine as (typeof CUISINES)[number]] : "Veg Thali"}
                className="plate w-18"
              />
              {cuisine || "Everything"}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="mt-5 flex flex-wrap gap-2">
        {CHOICES.map(([name, label, options]) => {
          const value = chosen.get(name) ?? "";
          return (
            <label
              key={name}
              className={`relative flex items-center rounded-full border-2 font-semibold transition-colors hover:border-ink has-focus-visible:outline-3 has-focus-visible:outline-yolk ${
                value ? "border-ink bg-act text-act-ink" : "border-line"
              }`}
            >
              <span className="sr-only">{label}</span>
              <select
                className="field-sizing-content h-10 appearance-none bg-transparent pr-9 pl-4 outline-none [&>option]:bg-page [&>option]:text-ink"
                value={value}
                onChange={(e) => set(name, e.target.value)}
              >
                {options.map(([v, title]) => (
                  <option key={v} value={v}>
                    {title}
                  </option>
                ))}
              </select>
              <Icon name="down" className="pointer-events-none absolute right-3 size-4" />
            </label>
          );
        })}
      </div>

      {error && <Failed text={error} retry={retry} />}
      {!data && loading && <Loading what="restaurants" />}
      {data && (
        <div aria-busy={loading}>
          <p role="status" className="mt-6 text-soft">
            {data.total_restaurants === 0
              ? "No restaurant has a dish that fits."
              : `${data.total_restaurants} ${data.total_restaurants === 1 ? "restaurant has" : "restaurants have"} dishes that fit your diet and allergies.`}
          </p>
          {data.total_restaurants === 0 && (
            <ul className="mt-2 max-w-prose space-y-1">
              {data.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          )}
          {data.total_restaurants === 0 && chosen.size > 0 && (
            <Link href="/" className="button-main mt-5" scroll={false} onClick={() => setText("")}>
              Clear the filters
            </Link>
          )}
          <ul className={`mt-4 transition-opacity ${loading ? "opacity-60" : ""}`}>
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
    <li className="settle grid gap-x-8 gap-y-5 border-t-2 border-line py-7 bar:grid-cols-[19rem_minmax(0,1fr)]">
      <div className="flex flex-col items-start">
        <h3 className="text-3xl">
          <Link
            href={`/restaurants/${r.restaurant_id}`}
            className="underline decoration-transparent decoration-3 underline-offset-6 transition-colors hover:decoration-ember"
          >
            {r.name}
          </Link>
        </h3>
        <p className="mt-2 leading-snug text-soft">
          {r.cuisine}, rated {r.rating.toFixed(1)}
          <br />
          {r.distance_km} km away
          {r.accepting_orders && Number.isFinite(fastest) && `, from ${fastest} min`}
          <br />
          Open {r.open_hours}
        </p>
        {!r.accepting_orders && <p className="mt-1 font-semibold text-hot">{r.closed_reason}</p>}
        {r.taking_preorders && <p className="chip my-3 bg-yolk">Pre-order for later</p>}
        <Link href={`/restaurants/${r.restaurant_id}`} className="link mt-4 bar:mt-auto">
          See the whole menu
        </Link>
      </div>
      <ul
        aria-label={`Dishes at ${r.name}`}
        // With no buttons inside, the strip itself has to take the focus so that keys can scroll it.
        tabIndex={r.accepting_orders || r.taking_preorders ? undefined : 0}
        className="relative -mx-3 flex snap-x gap-3 overflow-x-auto px-3 sm:mx-0 sm:grid sm:grid-cols-3 sm:px-0"
      >
        {r.dishes.map((dish) => (
          <Tile
            key={dish.dish_id}
            dish={dish}
            open={r.accepting_orders}
            later={r.taking_preorders}
          />
        ))}
      </ul>
    </li>
  );
}

function Tile(props: { dish: MatchingDish; open: boolean; later: boolean }) {
  const { dish, later } = props;
  const open = props.open || later;
  return (
    <li className="turns flex w-60 shrink-0 snap-start flex-col rounded-3xl bg-paper p-4 sm:w-auto">
      <div className="flex items-start justify-between gap-2">
        <Plate name={dish.name} className={`plate w-26 ${open ? "" : "opacity-45"}`} />
        <span className="text-2xl font-extrabold tabular-nums">{rupees(dish.price)}</span>
      </div>
      <p className="mt-3 flex gap-2 text-xl leading-tight font-bold">
        <span className="mt-1">
          <VegMark type={dish.veg_type} />
        </span>
        {dish.name}
      </p>
      <p className="mt-1.5 mb-4 text-base leading-snug text-soft">
        <span className="flex items-center gap-2">
          <Spice level={dish.spice_level} /> Rated {dish.rating.toFixed(1)}
        </span>
        {allergenText(dish)}
      </p>
      <div className="mt-auto">
        {open ? (
          <AddDish dish={dish} small later={later} />
        ) : (
          <span className="font-semibold text-hot">Closed right now.</span>
        )}
      </div>
    </li>
  );
}
