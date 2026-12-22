import type { Metadata } from "next";
import { Suspense } from "react";
import { GenieChat } from "@/components/genie-chat";
import { Loading } from "@/components/states";

export const metadata: Metadata = { title: "Genie" };

export default function Page() {
  return (
    <Suspense fallback={<Loading what="Genie" />}>
      <GenieChat />
    </Suspense>
  );
}
