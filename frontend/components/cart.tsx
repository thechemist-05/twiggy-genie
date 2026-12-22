"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, message } from "@/lib/api";
import { allergenName, moment, rupees, sameMoment } from "@/lib/format";
import { useShop } from "@/lib/shop";
import type { Cart, DeliveryTimes, Order, Preview } from "@/lib/types";
import { DeliveryTime } from "./delivery-time";
import { Dialog } from "./dialog";
import { Quantity } from "./dish";
import { VegMark } from "./marks";
import { Plate } from "./plate";
import { Failed, Loading } from "./states";

function Bill({ of }: { of: Pick<Cart, "subtotal" | "charges" | "total"> }) {
  return (
    <dl className="mt-3 border-t-3 border-dotted border-ink pt-3">
      {of.charges.length > 0 && (
        <>
          <Line label="Dishes" amount={of.subtotal} />
          {of.charges.map((c) => (
            <Line key={c.label} label={c.label} amount={c.amount} />
          ))}
        </>
      )}
      <div className="flex items-baseline justify-between text-2xl font-extrabold">
        <dt>Total</dt>
        <dd className="tabular-nums">{rupees(of.total)}</dd>
      </div>
    </dl>
  );
}

function Line({ label, amount }: { label: string; amount: number }) {
  return (
    <div className="flex justify-between text-soft">
      <dt>{label}</dt>
      <dd className="tabular-nums">{rupees(amount)}</dd>
    </div>
  );
}

export function CartPanel({ onLeave }: { onLeave?: () => void }) {
  const { cart, change, busy } = useShop();
  const [reviewing, setReviewing] = useState(false);
  if (!cart) return <Loading what="your cart" />;
  if (!cart.restaurant || cart.items.length === 0) {
    return (
      <div className="slip px-6 text-center">
        <svg viewBox="0 0 200 200" className="mx-auto mb-4 w-32" aria-hidden>
          <circle cx="100" cy="100" r="99" className="fill-ember" />
          <circle
            cx="100"
            cy="100"
            r="89"
            fill="none"
            className="stroke-cream"
            strokeWidth="6"
            strokeDasharray="6.4 9.13"
          />
          <circle cx="100" cy="100" r="79" className="fill-tofu" />
        </svg>
        <p className="text-xl font-bold">Nothing here yet</p>
        <p className="mt-1 text-balance text-soft">
          Add a dish, or ask Genie to pick something for you.
        </p>
      </div>
    );
  }
  return (
    <div>
      <div className="slip px-5 sm:px-6">
        <p className="flex flex-wrap items-baseline justify-between gap-x-4">
          <Link
            href={`/restaurants/${cart.restaurant.restaurant_id}`}
            onClick={onLeave}
            className="link text-xl"
          >
            {cart.restaurant.name}
          </Link>
          {cart.restaurant.taking_preorders ? (
            <span className="chip bg-yolk">Pre-order</span>
          ) : (
            cart.eta_minutes !== null && (
              <span className="text-soft">About {cart.eta_minutes} minutes</span>
            )
          )}
        </p>
        <ul className="mt-3">
          {cart.items.map((item) => (
            <li
              key={item.dish_id}
              className="turns grid grid-cols-[3.5rem_minmax(0,1fr)_auto] items-center gap-3 py-2.5"
            >
              <Plate name={item.name} className="plate" />
              <span className="leading-tight">
                <span className="flex gap-1.5 font-bold">
                  <span className="mt-0.5">
                    <VegMark type={item.veg_type} />
                  </span>
                  {item.name}
                </span>
                <span className="text-soft tabular-nums">{rupees(item.line_total)}</span>
              </span>
              <Quantity dishId={item.dish_id} name={item.name} value={item.quantity} />
            </li>
          ))}
        </ul>
        <Bill of={cart} />
      </div>
      {cart.changing_order && (
        <p className="mt-4 font-semibold">
          You are changing your pre-order for {moment(cart.changing_order.scheduled_for)}. It stays
          as it was until you save the changes.
        </p>
      )}
      <Warnings of={cart.warnings} />
      <button
        type="button"
        className="button-main mt-5 min-h-14 w-full"
        disabled={busy}
        onClick={() => setReviewing(true)}
      >
        {cart.restaurant.taking_preorders ? "Choose delivery time" : "Review order"}
      </button>
      <button
        type="button"
        className="mt-3 block w-full py-2 text-center text-soft underline-offset-4 hover:text-ink hover:underline"
        disabled={busy}
        onClick={() => void change(() => api.delete<Cart>("/cart"))}
      >
        {cart.changing_order ? "Leave the pre-order as it was" : "Empty cart"}
      </button>
      {reviewing && (
        <Checkout
          onClose={() => setReviewing(false)}
          onPlaced={() => {
            setReviewing(false);
            onLeave?.();
          }}
        />
      )}
    </div>
  );
}

export function Warnings({ of }: { of: { code: string; message: string }[] }) {
  if (of.length === 0) return null;
  return (
    <ul className="mt-4 space-y-1 rounded-2xl bg-yolk px-4 py-3 leading-snug font-semibold text-matcha">
      {of.map((w) => (
        <li key={w.code + w.message}>{w.message}</li>
      ))}
    </ul>
  );
}

/** The chosen time if it is still free, or the next one after it. */
function closest(times: DeliveryTimes, wanted: string | null): string | null {
  const all = times.days.flatMap((d) => d.times);
  const from = wanted ? Date.parse(wanted) : 0;
  return all.find((t) => Date.parse(t) >= from) ?? all[0] ?? null;
}

/** Preview, then place. The backend decides whether each step is allowed. */
function Checkout({ onClose, onPlaced }: { onClose: () => void; onPlaced: () => void }) {
  const { profile, cart, reload } = useShop();
  const router = useRouter();
  const changing = cart?.changing_order ?? null;
  const soon = Boolean(cart?.restaurant?.accepting_orders) && !changing;
  const [address, setAddress] = useState<string | null>(
    profile?.addresses.find((a) => a.id === changing?.address_id)?.id ?? null,
  );
  const [wanted, setWanted] = useState<string | null>(changing?.scheduled_for ?? null);
  const [times, setTimes] = useState<DeliveryTimes | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<ApiError | string | null>(null);
  const [second, setSecond] = useState<string | null>(null);
  const [placing, setPlacing] = useState(false);
  const [updating, setUpdating] = useState(false);

  useEffect(() => {
    let current = true;
    async function load() {
      const place: Record<string, string> = address ? { address_id: address } : {};
      const offered = await api.get<DeliveryTimes>(
        `/cart/delivery-times?${new URLSearchParams(place)}`,
      );
      const at = soon && !wanted ? null : closest(offered, wanted);
      const body = at ? { ...place, deliver_at: at } : place;
      const next = await api.post<Preview>("/orders/preview", body);
      if (!current) return;
      setTimes(offered);
      setPreview(next);
      setUpdating(false);
    }
    load().catch((e) => {
      if (!current) return;
      setPreview(null);
      setUpdating(false);
      setError(e instanceof ApiError ? e : message(e));
    });
    return () => {
      current = false;
    };
  }, [address, attempt, wanted, soon]);

  function again(nextAddress = address) {
    setPreview(null);
    setError(null);
    setSecond(null);
    setAddress(nextAddress);
    setAttempt((n) => n + 1);
  }

  /** The picker stays in place while the new time is checked. */
  function deliverAt(at: string | null) {
    setUpdating(true);
    setWanted(at);
  }

  async function place(confirmationId: string) {
    setPlacing(true);
    try {
      const order = await api.post<Order>("/orders", { confirmation_id: confirmationId });
      onPlaced();
      router.push(`/orders/${order.order_id}?new=1`);
      await reload();
    } catch (e) {
      if (e instanceof ApiError && e.code === "HIGH_VALUE_CONFIRMATION_REQUIRED") {
        setSecond(String(e.details.confirmation_id));
      } else {
        setPreview(null);
        setError(e instanceof ApiError ? e : message(e));
        await reload();
      }
    } finally {
      setPlacing(false);
    }
  }

  return (
    <Dialog title={second ? "Confirm a large order" : "Check your order"} onClose={onClose}>
      {error && (
        <>
          <Failed
            text={typeof error === "string" ? error : error.message}
            retry={() => void reload().then(() => again(null))}
          />
          {error instanceof ApiError && error.code === "ADDRESS_REQUIRED" && (
            <Link href="/settings#addresses" className="button-main w-full" onClick={onPlaced}>
              Add an address
            </Link>
          )}
        </>
      )}
      {!preview && !error && <Loading what="the final price and time" />}
      {preview && !second && (
        <>
          <div className="slip px-5 sm:px-6">
            <p className="text-xl font-bold">{preview.restaurant.name}</p>
            <ul className="mt-2">
              {preview.items.map((item) => (
                <li key={item.dish_id} className="flex items-baseline justify-between gap-4 py-0.5">
                  <span>
                    {item.quantity} × {item.name}
                  </span>
                  <span className="tabular-nums">{rupees(item.line_total)}</span>
                </li>
              ))}
            </ul>
            <Bill of={preview} />
          </div>
          <div className="mt-4">
            {profile && profile.addresses.length > 1 ? (
              <label className="block">
                <span className="font-semibold">Deliver to</span>
                <select
                  className="field mt-1"
                  value={address ?? profile.addresses.find((a) => a.is_default)?.id ?? ""}
                  onChange={(e) => again(e.target.value)}
                >
                  {profile.addresses.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.label}: {a.line1}, {a.city}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <p>
                <span className="font-semibold">Deliver to</span> {preview.delivery_address.label}:{" "}
                {preview.delivery_address.line1}, {preview.delivery_address.city}
              </p>
            )}
            {times && (times.days.length > 0 || preview.deliver_at) && (
              <div className="mt-4 mb-3">
                <DeliveryTime
                  times={times}
                  value={updating ? wanted : preview.deliver_at}
                  soon={soon}
                  onChange={deliverAt}
                />
              </div>
            )}
            <p className="mt-1">
              {preview.deliver_at ? (
                <>
                  <span className="font-semibold">Pre-order for</span> {moment(preview.deliver_at)}
                </>
              ) : (
                <>
                  <span className="font-semibold">Arrives in</span> about {preview.eta_minutes}{" "}
                  minutes
                </>
              )}
              {!preview.deliver_at &&
                preview.delivery_address.location_approximate &&
                ` (measured from the centre of ${preview.delivery_address.city})`}
            </p>
            {preview.allergens_avoided.length > 0 && (
              <p className="mt-1">
                <span className="font-semibold">Checked:</span> none of these dishes list{" "}
                {preview.allergens_avoided.map(allergenName).join(" or ")}.
              </p>
            )}
          </div>
          <Warnings
            of={[
              ...(preview.deliver_at && wanted && !sameMoment(wanted, preview.deliver_at)
                ? [
                    {
                      code: "TIME_MOVED",
                      message: `${moment(wanted)} is not free for this order, so the closest later time is chosen.`,
                    },
                  ]
                : []),
              ...preview.warnings,
            ]}
          />
          {preview.deliver_at && (
            <p className="mt-4 text-soft">
              {preview.restaurant.closed_reason} Your order is kept until then and sent to the
              restaurant in time to cook it. You can change or cancel it before that.
            </p>
          )}
          <button
            type="button"
            className="button-main mt-6 min-h-14 w-full"
            disabled={placing || updating}
            onClick={() => void place(preview.confirmation_id)}
          >
            {placing
              ? "Placing…"
              : `${preview.changes_order_id ? "Save changes" : preview.deliver_at ? "Schedule order" : "Place order"}, ${rupees(preview.total)}`}
          </button>
        </>
      )}
      {preview && second && (
        <>
          <p>
            This order comes to <strong className="text-hot">{rupees(preview.total)}</strong>.
            Orders this large need a second yes, so nothing is ordered by accident.
          </p>
          <button
            type="button"
            className="button-main mt-6 min-h-14 w-full"
            disabled={placing}
            onClick={() => void place(second)}
          >
            {placing ? "Placing…" : `Yes, order for ${rupees(preview.total)}`}
          </button>
          <button type="button" className="button-plain mt-3 min-h-14 w-full" onClick={onClose}>
            Go back
          </button>
        </>
      )}
    </Dialog>
  );
}
