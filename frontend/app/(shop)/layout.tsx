import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Shell } from "@/components/shell";
import { ShopProvider } from "@/lib/shop";

/** Only a convenience: the backend checks the token on every request. */
export default async function ShopLayout({ children }: { children: React.ReactNode }) {
  if (!(await cookies()).has("twiggy_session")) redirect("/welcome");
  return (
    <ShopProvider>
      <Shell>{children}</Shell>
    </ShopProvider>
  );
}
