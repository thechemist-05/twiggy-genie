"use client";

import Link from "next/link";
import { useState } from "react";
import { Plate } from "@/components/plate";
import { Stage } from "@/components/stage";
import { Failed, Loading } from "@/components/states";
import { date, moment, rupees, statusText, time } from "@/lib/format";
import { useLoad } from "@/lib/use-load";
import type { Order } from "@/lib/types";

const PAGE = 20;

export default function Page() {
  const [shown, setShown] = useState(PAGE);
  const { data, error, loading, retry } = useLoad<Order[]>(`/orders?limit=${shown}`);
  return (
    <>
      <Stage tone="paper" title="Your orders" />
      <div className="px-3 sm:px-8 bar:px-12">
        {error && <Failed text={error} retry={retry} />}
        {!data && loading && <Loading what="your orders" />}
        {data?.length === 0 && (
          <div className="py-10">
            <p className="text-2xl">You have not ordered yet.</p>
            <Link href="/" className="button-main mt-5">
              Find something to eat
            </Link>
          </div>
        )}
        <ul>
          {data?.map((o) => (
            <Row key={o.order_id} order={o} />
          ))}
        </ul>
        {data && data.length === shown && shown < 100 && (
          <button
            type="button"
            className="button-plain mt-6"
            onClick={() => setShown(shown + PAGE)}
          >
            Show older orders
          </button>
        )}
      </div>
    </>
  );
}

function Row({ order: o }: { order: Order }) {
  const active = o.status !== "DELIVERED" && o.status !== "CANCELLED";
  return (
    <li className="settle border-b-2 border-line">
      <Link
        href={`/orders/${o.order_id}`}
        className="group turns grid grid-cols-[1fr_auto] items-center gap-x-6 gap-y-3 py-6 sm:grid-cols-[11rem_minmax(0,1fr)_auto]"
      >
        <span className="col-span-2 flex sm:col-span-1">
          {o.items.slice(0, 3).map((item, i) => (
            <span
              key={item.dish_id}
              className={`w-20 shrink-0 ${i ? "-ml-9" : ""}`}
              style={{ zIndex: 3 - i }}
            >
              <Plate name={item.name} className="plate" />
            </span>
          ))}
        </span>
        <span className="min-w-0">
          <span className="block font-display text-2xl leading-tight font-bold tracking-tight decoration-ember decoration-3 underline-offset-6 group-hover:underline">
            {o.restaurant_name}
          </span>
          <span className="mt-1 block leading-snug">
            {o.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}
          </span>
          {o.scheduled_for && (
            <span className="mt-1 block font-semibold">
              Pre-order for {moment(o.scheduled_for)}
            </span>
          )}
          <span className="mt-1 block text-base text-soft">
            Ordered {date(o.placed_at)}, {time(o.placed_at)}
          </span>
        </span>
        <span className="flex flex-col items-end gap-2 self-start sm:self-center">
          <span className="text-2xl font-extrabold tabular-nums">{rupees(o.total)}</span>
          <span className={active ? "chip bg-yolk" : "text-base text-soft"}>
            {statusText(o.status, o)}
          </span>
        </span>
      </Link>
    </li>
  );
}
