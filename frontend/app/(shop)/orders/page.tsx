"use client";

import Link from "next/link";
import { useState } from "react";
import { Failed, Loading } from "@/components/states";
import { date, rupees, STATUS_TEXT, time } from "@/lib/format";
import { useLoad } from "@/lib/use-load";
import type { Order } from "@/lib/types";

const PAGE = 20;

export default function Page() {
  const [shown, setShown] = useState(PAGE);
  const { data, error, loading, retry } = useLoad<Order[]>(`/orders?limit=${shown}`);
  return (
    <>
      <h1 className="text-3xl font-bold sm:text-4xl">Your orders</h1>
      {error && <Failed text={error} retry={retry} />}
      {!data && loading && <Loading what="your orders" />}
      {data?.length === 0 && (
        <p className="mt-4">
          You have not ordered yet.{" "}
          <Link href="/" className="font-semibold text-leaf underline">
            Find something to eat
          </Link>
        </p>
      )}
      <ul className="mt-4 divide-y divide-line rounded-xl border border-line bg-card px-4 empty:hidden">
        {data?.map((o) => {
          const active = o.status !== "DELIVERED" && o.status !== "CANCELLED";
          return (
            <li key={o.order_id}>
              <Link href={`/orders/${o.order_id}`} className="group block py-4">
                <span className="flex items-baseline">
                  <span className="font-semibold group-hover:underline">{o.restaurant_name}</span>
                  <span className="leader" aria-hidden />
                  <span className="font-semibold tabular-nums">{rupees(o.total)}</span>
                </span>
                <span className="block text-base text-soft">
                  {o.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}
                </span>
                <span className="mt-1 block text-base">
                  <span className={active ? "font-bold text-leaf" : "text-soft"}>
                    {STATUS_TEXT[o.status]}
                  </span>
                  <span className="text-soft">
                    {" "}
                    · ordered {date(o.placed_at)}, {time(o.placed_at)}
                  </span>
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      {data && data.length === shown && shown < 100 && (
        <button type="button" className="button-plain mt-4" onClick={() => setShown(shown + PAGE)}>
          Show older orders
        </button>
      )}
    </>
  );
}
