import type { Metadata } from "next";
import { KitchenOrders } from "./orders";

export const metadata: Metadata = { title: "Restaurant orders" };

export default function Page() {
  return (
    <main className="mx-auto min-h-dvh max-w-[100rem] p-2 pb-12 sm:p-3 sm:pb-12">
      <KitchenOrders />
    </main>
  );
}
