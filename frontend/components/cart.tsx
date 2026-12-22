"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, message } from "@/lib/api";
import { allergenName, rupees } from "@/lib/format";
import { useShop } from "@/lib/shop";
import type { Cart, Order, Preview } from "@/lib/types";
import { Dialog } from "./dialog";
import { Quantity } from "./dish-row";
import { VegMark } from "./marks";
import { Failed, Loading } from "./states";

function Bill({ of }: { of: Pick<Cart, "subtotal" | "charges" | "total"> }) {
  return (
    <dl className="mt-3 border-t border-dashed border-line pt-3">
      {of.charges.length > 0 && (
        <>
          <Line label="Dishes" amount={of.subtotal} />
          {of.charges.map((c) => (
            <Line key={c.label} label={c.label} amount={c.amount} />
          ))}
        </>
      )}
      <div className="flex justify-between text-xl font-bold">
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
      <p className="text-soft">
        Nothing here yet. Add a dish, or ask Genie to pick something for you.
      </p>
    );
  }
  return (
    <div>
      <p>
        <Link
          href={`/restaurants/${cart.restaurant.restaurant_id}`}
          onClick={onLeave}
          className="font-semibold text-leaf underline decoration-line underline-offset-4 hover:decoration-leaf"
        >
          {cart.restaurant.name}
        </Link>
        {cart.eta_minutes !== null && (
          <span className="block text-base text-soft">About {cart.eta_minutes} minutes</span>
        )}
      </p>
      <ul className="mt-2 divide-y divide-line">
        {cart.items.map((item) => (
          <li key={item.dish_id} className="flex items-center gap-2 py-3">
            <VegMark type={item.veg_type} />
            <span className="min-w-0 flex-1 leading-snug">
              {item.name}
              <span className="block text-base text-soft tabular-nums">
                {rupees(item.line_total)}
              </span>
            </span>
            <Quantity dishId={item.dish_id} name={item.name} value={item.quantity} />
          </li>
        ))}
      </ul>
      <Bill of={cart} />
      <Warnings of={cart.warnings} />
      <button
        type="button"
        className="button-main mt-4 w-full"
        disabled={busy}
        onClick={() => setReviewing(true)}
      >
        Review order
      </button>
      <button
        type="button"
        className="button mt-1 w-full text-soft hover:text-ink"
        disabled={busy}
        onClick={() => void change(() => api.delete<Cart>("/cart"))}
      >
        Empty cart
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

function Warnings({ of }: { of: { code: string; message: string }[] }) {
  if (of.length === 0) return null;
  return (
    <ul className="mt-3 space-y-1 rounded-lg bg-turmeric-tint p-3 text-base">
      {of.map((w) => (
        <li key={w.code + w.message}>{w.message}</li>
      ))}
    </ul>
  );
}

/** Preview, then place. The backend decides whether each step is allowed. */
function Checkout({ onClose, onPlaced }: { onClose: () => void; onPlaced: () => void }) {
  const { profile, reload } = useShop();
  const router = useRouter();
  const [address, setAddress] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<ApiError | string | null>(null);
  const [second, setSecond] = useState<string | null>(null);
  const [placing, setPlacing] = useState(false);

  useEffect(() => {
    let current = true;
    api.post<Preview>("/orders/preview", address ? { address_id: address } : {}).then(
      (p) => current && setPreview(p),
      (e) => current && setError(e instanceof ApiError ? e : message(e)),
    );
    return () => {
      current = false;
    };
  }, [address, attempt]);

  function again(nextAddress = address) {
    setPreview(null);
    setError(null);
    setSecond(null);
    setAddress(nextAddress);
    setAttempt((n) => n + 1);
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
            retry={() => again(null)}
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
          <p className="font-semibold">{preview.restaurant.name}</p>
          <ul className="mt-2">
            {preview.items.map((item) => (
              <li key={item.dish_id} className="flex items-baseline">
                <span>
                  {item.quantity} × {item.name}
                </span>
                <span className="leader" aria-hidden />
                <span className="tabular-nums">{rupees(item.line_total)}</span>
              </li>
            ))}
          </ul>
          <Bill of={preview} />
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
            <p className="mt-1">
              <span className="font-semibold">Arrives in</span> about {preview.eta_minutes} minutes
              {preview.delivery_address.location_approximate &&
                ` (measured from the centre of ${preview.delivery_address.city})`}
            </p>
            {preview.allergens_avoided.length > 0 && (
              <p className="mt-1">
                <span className="font-semibold">Checked:</span> none of these dishes list{" "}
                {preview.allergens_avoided.map(allergenName).join(" or ")}.
              </p>
            )}
          </div>
          <Warnings of={preview.warnings} />
          <button
            type="button"
            className="button-main mt-5 w-full"
            disabled={placing}
            onClick={() => void place(preview.confirmation_id)}
          >
            {placing ? "Placing…" : `Place order, ${rupees(preview.total)}`}
          </button>
        </>
      )}
      {preview && second && (
        <>
          <p>
            This order comes to <strong>{rupees(preview.total)}</strong>. Orders this large need a
            second yes, so nothing is ordered by accident.
          </p>
          <button
            type="button"
            className="button-main mt-5 w-full"
            disabled={placing}
            onClick={() => void place(second)}
          >
            {placing ? "Placing…" : `Yes, order for ${rupees(preview.total)}`}
          </button>
          <button type="button" className="button-plain mt-2 w-full" onClick={onClose}>
            Go back
          </button>
        </>
      )}
    </Dialog>
  );
}
