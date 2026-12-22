import type { Status } from "./types";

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

export const STATUS_TEXT: Record<Status, string> = {
  PLACED: "Order placed",
  ACCEPTED: "Accepted by the restaurant",
  PREPARING: "Being prepared",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

export const allergenName = (code: string) => code.replaceAll("_", " ");
