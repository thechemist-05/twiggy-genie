"use client";

import { useCallback, useEffect, useState } from "react";
import { Stage } from "@/components/stage";
import { Failed, Loading } from "@/components/states";
import { api, ApiError, message } from "@/lib/api";
import { moment, statusText } from "@/lib/format";
import type { KitchenOrder, KitchenQueue } from "@/lib/types";

const EVERY = 10_000;

/** What a restaurant has to cook now, and the pre-orders that will join it. */
export function KitchenOrders() {
  const [queue, setQueue] = useState<KitchenQueue | null>(null);
  const [locked, setLocked] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setQueue(await api.get<KitchenQueue>("/kitchen/orders"));
      setError(null);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        setQueue(null);
        setLocked(true);
      } else setError(message(e));
    }
  }, []);

  useEffect(() => {
    if (locked) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the first load of server data
    void load();
    const timer = setInterval(() => void load(), EVERY);
    return () => clearInterval(timer);
  }, [load, locked]);

  if (locked) {
    return (
      <Key
        onOpen={(opened) => {
          setQueue(opened);
          setLocked(false);
        }}
      />
    );
  }
  return (
    <>
      <Stage tone="matcha" title={queue?.restaurant_name ?? "Restaurant orders"}>
        {queue && (
          <ul className="mt-5 flex flex-wrap gap-2">
            <li className="chip">Open {queue.open_hours}</li>
            <li className="chip bg-yolk">{queue.active.length} active</li>
            <li className="chip">{queue.scheduled.length} scheduled</li>
          </ul>
        )}
      </Stage>
      <div className="px-3 sm:px-8 bar:px-12">
        {error && <Failed text={error} retry={() => void load()} />}
        {!queue && !error && <Loading what="orders" />}
        {queue && (
          <>
            <Queue title="Active orders" none="Nothing to cook right now." orders={queue.active} />
            <Queue
              title="Scheduled for later"
              none="No pre-orders are waiting."
              orders={queue.scheduled}
            />
            <button
              type="button"
              className="button-plain mt-10"
              onClick={() =>
                void api.delete("/kitchen/session").then(
                  () => {
                    setQueue(null);
                    setLocked(true);
                  },
                  (e) => setError(message(e)),
                )
              }
            >
              Close this queue
            </button>
          </>
        )}
      </div>
    </>
  );
}

function Queue(props: { title: string; none: string; orders: KitchenOrder[] }) {
  return (
    <section aria-label={props.title} className="pt-12">
      <h2 className="text-4xl">{props.title}</h2>
      {props.orders.length === 0 && <p className="mt-3 text-soft">{props.none}</p>}
      <ul className="mt-5 grid gap-5 sm:grid-cols-2 bar:grid-cols-3">
        {props.orders.map((o) => (
          <li key={o.order_id} className="slip px-6">
            <p className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xl font-bold">{o.order_id.slice(0, 8).toUpperCase()}</span>
              {o.is_preorder && <span className="chip bg-yolk">Pre-order</span>}
            </p>
            <ul className="mt-3 text-xl leading-snug">
              {o.items.map((item) => (
                <li key={item.dish_id}>
                  {item.quantity} × {item.name}
                </li>
              ))}
            </ul>
            <dl className="mt-3 border-t-3 border-dotted border-ink pt-3">
              <Fact label="Status" value={statusText(o.status, o)} />
              {o.arrives_at && <Fact label="Joins active orders" value={moment(o.arrives_at)} />}
              <Fact label="Start cooking" value={moment(o.start_cooking_at)} />
              <Fact label="Deliver by" value={moment(o.deliver_at)} />
            </dl>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4 leading-snug">
      <dt className="text-soft">{label}</dt>
      <dd className="text-right font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

function Key({ onOpen }: { onOpen: (queue: KitchenQueue) => void }) {
  const [key, setKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [opening, setOpening] = useState(false);

  async function open() {
    setOpening(true);
    setError(null);
    try {
      onOpen(await api.post<KitchenQueue>("/kitchen/session", { key }));
    } catch (e) {
      setError(message(e));
      setOpening(false);
    }
  }

  return (
    <>
      <Stage tone="matcha" title="Restaurant orders" />
      <form
        className="max-w-xl px-3 pt-8 sm:px-8 bar:px-12"
        onSubmit={(e) => {
          e.preventDefault();
          void open();
        }}
      >
        {error && <Failed text={error} />}
        <label className="block">
          <span className="font-semibold">Restaurant key</span>
          <input
            type="password"
            autoComplete="off"
            required
            className="field mt-1"
            value={key}
            onChange={(e) => setKey(e.target.value)}
          />
        </label>
        <button type="submit" className="button-main mt-5" disabled={opening}>
          {opening ? "Opening…" : "Open the queue"}
        </button>
      </form>
    </>
  );
}
