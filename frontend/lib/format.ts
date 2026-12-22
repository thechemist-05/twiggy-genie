import type { Order, Status } from "./types";

export const rupees = (amount: number) => `₹${amount.toLocaleString("en-IN")}`;

const clock = new Intl.DateTimeFormat("en-IN", {
  hour: "numeric",
  minute: "2-digit",
  timeZone: "Asia/Kolkata",
});
const day = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  timeZone: "Asia/Kolkata",
});
export const time = (iso: string) => clock.format(new Date(iso));
export const date = (iso: string) => day.format(new Date(iso));

const weekday = new Intl.DateTimeFormat("en-IN", { weekday: "short", timeZone: "Asia/Kolkata" });
const DAY = 86_400_000;
export const sameMoment = (a: string, b: string) => Date.parse(a) === Date.parse(b);
/** "Today", "Tomorrow" or "Fri, 25 Dec", by the calendar in India. */
export function dayName(iso: string) {
  const now = Date.now();
  if (date(iso) === day.format(now)) return "Today";
  if (date(iso) === day.format(now + DAY)) return "Tomorrow";
  return `${weekday.format(new Date(iso))}, ${date(iso)}`;
}
/** A day and a time, for something that may be days away. */
export const moment = (iso: string) =>
  `${weekday.format(new Date(iso))}, ${date(iso)}, ${time(iso)}`;

export const STATUS_TEXT: Record<Status, string> = {
  SCHEDULED: "Scheduled",
  PLACED: "Order placed",
  ACCEPTED: "Accepted by the restaurant",
  PREPARING: "Being prepared",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

/** A pre-order was agreed to when it was placed, so its restaurant confirms it. */
export const statusText = (status: Status, order: Pick<Order, "is_preorder">) =>
  order.is_preorder && status === "ACCEPTED" ? "Confirmed" : STATUS_TEXT[status];

export const allergenName = (code: string) => code.replaceAll("_", " ");
