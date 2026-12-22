"use client";

import { useState } from "react";
import { api, message } from "@/lib/api";
import { dayName, moment, sameMoment, time } from "@/lib/format";
import type { DeliveryTimes, Order } from "@/lib/types";
import { useLoad } from "@/lib/use-load";
import { Dialog } from "./dialog";
import { Failed, Loading } from "./states";

const NOW = "now";
const dayOf = (times: DeliveryTimes, at: string) =>
  times.days.find((d) => d.times.some((t) => sameMoment(t, at)));

/** A day and a time, from those the restaurant can keep. `value` is null for "as soon as possible". */
export function DeliveryTime(props: {
  times: DeliveryTimes;
  value: string | null;
  soon?: boolean;
  onChange: (at: string | null) => void;
}) {
  const { times, value, soon = false, onChange } = props;
  const day = value ? dayOf(times, value) : undefined;
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="block">
        <span className="font-semibold">Delivery day</span>
        <select
          className="field mt-1"
          value={day?.date ?? NOW}
          onChange={(e) =>
            onChange(times.days.find((d) => d.date === e.target.value)?.times[0] ?? null)
          }
        >
          {soon && <option value={NOW}>As soon as possible</option>}
          {times.days.map((d) => (
            <option key={d.date} value={d.date}>
              {dayName(d.times[0]!)}
            </option>
          ))}
        </select>
      </label>
      {day && value && (
        <label className="block">
          <span className="font-semibold">Delivery time</span>
          <select
            className="field mt-1"
            value={day.times.find((t) => sameMoment(t, value))}
            onChange={(e) => onChange(e.target.value)}
          >
            {day.times.map((t) => (
              <option key={t} value={t}>
                {time(t)}
              </option>
            ))}
          </select>
        </label>
      )}
    </div>
  );
}

/** Moves a pre-order that the restaurant has not received yet. */
export function ChangeTime(props: {
  order: Order;
  onClose: () => void;
  onChanged: (order: Order) => void;
}) {
  const { order, onClose, onChanged } = props;
  const path = `/orders/${order.order_id}`;
  const { data, error, retry } = useLoad<DeliveryTimes>(`${path}/delivery-times`);
  const [picked, setPicked] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const current = order.scheduled_for;
  const fits = data && current && dayOf(data, current) ? current : null;
  const value = picked ?? fits ?? data?.days[0]?.times[0] ?? null;

  async function save() {
    setSaving(true);
    setProblem(null);
    try {
      onChanged(await api.patch<Order>(`${path}/schedule`, { deliver_at: value }));
      onClose();
    } catch (e) {
      setProblem(message(e));
      setPicked(null);
      retry();
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog title="Change delivery time" onClose={onClose}>
      {(error ?? problem) && <Failed text={(error ?? problem)!} />}
      {!data && !error && <Loading what="delivery times" />}
      {data && !value && <p>{order.restaurant_name} has no free delivery time in the next days.</p>}
      {data && value && (
        <>
          <DeliveryTime times={data} value={value} onChange={setPicked} />
          <p className="mt-3 text-soft">
            {order.restaurant_name} is open {data.open_hours}, India time.
          </p>
          <button
            type="button"
            className="button-main mt-6 min-h-14 w-full"
            disabled={saving}
            onClick={() => void save()}
          >
            {saving ? "Saving…" : `Deliver on ${moment(value)}`}
          </button>
        </>
      )}
    </Dialog>
  );
}
