import { Suspense } from "react";
import { Discover } from "@/components/discover";
import { Loading } from "@/components/states";

export default function Page() {
  return (
    <Suspense fallback={<Loading what="restaurants" />}>
      <Discover />
    </Suspense>
  );
}
