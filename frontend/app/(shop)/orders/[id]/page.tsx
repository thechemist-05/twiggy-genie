"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { Warnings } from "@/components/cart";
import { ChangeTime } from "@/components/delivery-time";
import { Dialog } from "@/components/dialog";
import { Icon } from "@/components/icons";
import { Plate } from "@/components/plate";
import { Stage } from "@/components/stage";
import { Tracker } from "@/components/tracker";
import { Failed, Loading } from "@/components/states";
import { api, ApiError, events, message } from "@/lib/api";
import { date, moment, rupees, statusText, time } from "@/lib/format";
import { useShop } from "@/lib/shop";
import type { Cart, Order } from "@/lib/types";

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
  const { tell, setCart, setCartOpen } = useShop();
  const [cancelling, setCancelling] = useState(false);
  const [asking, setAsking] = useState<"time" | "dishes" | null>(null);
  if (error || !order) {
    return (
      <Stage tone="matcha" title="Your order">
        {error ? <Failed text={error} /> : <Loading what="your order" />}
      </Stage>
    );
  }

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

  /** The dishes go to the cart. The order itself changes only when that cart is confirmed. */
  async function changeDishes(replace: boolean) {
    try {
      const body = { replace_cart: replace };
      setCart(await api.post<Cart>(`/orders/${id}/change`, body));
      setAsking(null);
      setCartOpen(true);
    } catch (e) {
      if (e instanceof ApiError && e.code === "CART_NOT_EMPTY") setAsking("dishes");
      else tell(message(e));
    }
  }

  const title =
    isNew && order.status === "PLACED"
      ? "Order placed. Thank you!"
      : isNew && order.status === "SCHEDULED"
        ? "Pre-order scheduled. Thank you!"
        : statusText(order.status, order);
  return (
    <>
      <Stage tone="matcha" title={title}>
        <p className="mt-3 text-xl">
          {order.restaurant_name}
          {order.estimated_delivery_at && !finished(order) && (
            <>
              , arriving {order.is_preorder ? "on" : "around"}{" "}
              <strong className="text-yolk">
                {(order.is_preorder ? moment : time)(order.estimated_delivery_at)}
              </strong>
            </>
          )}
        </p>
        {order.is_preorder && <p className="chip my-2 bg-yolk">Pre-order</p>}
        {order.status_reason && <p className="mt-2 max-w-prose">{order.status_reason}</p>}
        {order.problem && (
          <div className="max-w-prose">
            <Warnings
              of={[
                {
                  code: "PROBLEM",
                  message: `${order.problem} If this is still so when it is time to cook, the order will be cancelled. You can change it below.`,
                },
              ]}
            />
          </div>
        )}
        {!finished(order) && (
          <p role="status" className="text-soft">
            {live ? "This page updates by itself." : "Reconnecting to live updates…"}
          </p>
        )}
        <Tracker order={order} />
      </Stage>

      <div className="grid gap-x-16 gap-y-10 px-1 pt-12 sm:px-8 bar:grid-cols-[minmax(0,1fr)_22rem] bar:px-12">
        <section className="slip px-5 sm:px-8">
          <h2 className="text-3xl">What you ordered</h2>
          <ul className="mt-4">
            {order.items.map((item) => (
              <li
                key={item.dish_id}
                className="turns grid grid-cols-[4rem_minmax(0,1fr)_auto] items-center gap-4 py-2 text-xl"
              >
                <Plate name={item.name} className="plate" />
                <span className="leading-tight font-semibold">
                  {item.quantity} × {item.name}
                </span>
                <span className="tabular-nums">{rupees(item.unit_price * item.quantity)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 flex items-baseline justify-between border-t-3 border-dotted border-ink pt-4 text-3xl font-extrabold">
            <span>Total</span>
            <span className="tabular-nums">{rupees(order.total)}</span>
          </p>
        </section>
        <section className="px-3 sm:px-0">
          <h2 className="text-3xl">Going to {order.delivery_address.label}</h2>
          <p className="mt-3 text-xl leading-snug">
            {order.delivery_address.line1}, {order.delivery_address.city}
          </p>
          <p className="mt-3 text-soft">
            Ordered {date(order.placed_at)} at {time(order.placed_at)}
            {order.scheduled_for && (
              <>
                <br />
                Scheduled for {moment(order.scheduled_for)}
              </>
            )}
            <br />
            Order number {order.order_id.slice(0, 8).toUpperCase()}
          </p>
          {order.can_change && order.changes_until && (
            <>
              <p className="mt-6">
                {order.restaurant_name} gets this order on {moment(order.changes_until)}. Until then
                you can change it.
              </p>
              <div className="mt-3 flex flex-wrap gap-3">
                <button type="button" className="button-plain" onClick={() => setAsking("time")}>
                  Change delivery time
                </button>
                <button
                  type="button"
                  className="button-plain"
                  onClick={() => void changeDishes(false)}
                >
                  Change dishes
                </button>
              </div>
            </>
          )}
          {order.can_cancel && (
            <button
              type="button"
              className="button-plain mt-6"
              disabled={cancelling}
              onClick={() => void cancel()}
            >
              {cancelling ? "Cancelling…" : "Cancel this order"}
            </button>
          )}
          <Link href="/orders" className="link mt-8 flex w-fit items-center gap-2">
            <Icon name="left" className="size-5" /> All orders
          </Link>
        </section>
      </div>
      {asking === "time" && (
        <ChangeTime order={order} onClose={() => setAsking(null)} onChanged={setOrder} />
      )}
      {asking === "dishes" && (
        <Dialog title="Empty your cart?" onClose={() => setAsking(null)}>
          <p>
            Your cart has other dishes. To change this pre-order, they have to make way for the
            dishes in it.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <button
              type="button"
              className="button-main flex-1"
              onClick={() => void changeDishes(true)}
            >
              Empty and change
            </button>
            <button type="button" className="button-plain flex-1" onClick={() => setAsking(null)}>
              Keep my cart
            </button>
          </div>
        </Dialog>
      )}
    </>
  );
}
