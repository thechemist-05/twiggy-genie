"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { Tracker } from "@/components/tracker";
import { Failed, Loading } from "@/components/states";
import { api, ApiError, events, message } from "@/lib/api";
import { date, rupees, STATUS_TEXT, time } from "@/lib/format";
import { useShop } from "@/lib/shop";
import type { Order } from "@/lib/types";

const finished = (o: Order | null) => o?.status === "DELIVERED" || o?.status === "CANCELLED";

/** Follow the order live. If the connection drops, try again a little later each time. */
function useOrder(id: string) {
  const [order, setOrder] = useState<Order | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [live, setLive] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
    async function follow() {
      let latest: Order | null = null;
      for (let delay = 1000; !controller.signal.aborted; delay = Math.min(delay * 2, 30_000)) {
        try {
          const path = `/orders/${encodeURIComponent(id)}/events`;
          for await (const event of events("GET", path, undefined, controller.signal)) {
            latest = event.data as Order;
            delay = 1000;
            setOrder(latest);
            setError(null);
            setLive(true);
          }
        } catch (e) {
          if (controller.signal.aborted) return;
          if (e instanceof ApiError && [404, 422].includes(e.status)) {
            setError(e.message);
            return;
          }
        }
        setLive(false);
        if (finished(latest)) return;
        await wait(delay);
      }
    }
    void follow();
    return () => controller.abort();
  }, [id]);
  return { order, setOrder, error, live };
}

export default function Page({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ new?: string }>;
}) {
  const { id } = use(params);
  const isNew = use(searchParams).new === "1";
  const { order, setOrder, error, live } = useOrder(id);
  const { tell } = useShop();
  const [cancelling, setCancelling] = useState(false);
  if (error) return <Failed text={error} />;
  if (!order) return <Loading what="your order" />;

  async function cancel() {
    setCancelling(true);
    try {
      setOrder(await api.post<Order>(`/orders/${id}/cancel`));
    } catch (e) {
      tell(message(e));
    } finally {
      setCancelling(false);
    }
  }

  return (
    <>
      <Link href="/orders" className="text-leaf underline underline-offset-2">
        All orders
      </Link>
      <h1 className="mt-2 text-3xl font-bold sm:text-4xl">
        {isNew && order.status === "PLACED"
          ? "Order placed. Thank you!"
          : STATUS_TEXT[order.status]}
      </h1>
      <p className="mt-1 text-lg">
        {order.restaurant_name}
        {order.estimated_delivery_at && (
          <>
            , arriving around <strong>{time(order.estimated_delivery_at)}</strong>
          </>
        )}
      </p>
      {!finished(order) && (
        <p role="status" className="text-base text-soft">
          {live ? "This page updates by itself." : "Reconnecting to live updates…"}
        </p>
      )}

      <div className="mt-6 grid gap-8 md:grid-cols-2">
        <Tracker order={order} />
        <section>
          <h2 className="text-xl font-bold">What you ordered</h2>
          <ul className="mt-2">
            {order.items.map((item) => (
              <li key={item.dish_id} className="flex items-baseline">
                <span>
                  {item.quantity} × {item.name}
                </span>
                <span className="leader" aria-hidden />
                <span className="tabular-nums">{rupees(item.unit_price * item.quantity)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 flex justify-between border-t border-dashed border-line pt-3 text-xl font-bold">
            <span>Total</span>
            <span className="tabular-nums">{rupees(order.total)}</span>
          </p>
          <p className="mt-4 text-base text-soft">
            To {order.delivery_address.label}: {order.delivery_address.line1},{" "}
            {order.delivery_address.city}
            <br />
            Ordered {date(order.placed_at)} at {time(order.placed_at)}
            <br />
            Order number {order.order_id.slice(0, 8).toUpperCase()}
          </p>
          {order.can_cancel && (
            <button
              type="button"
              className="button-plain mt-4 text-chilli"
              disabled={cancelling}
              onClick={() => void cancel()}
            >
              {cancelling ? "Cancelling…" : "Cancel this order"}
            </button>
          )}
        </section>
      </div>
    </>
  );
}
