"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { rupees } from "@/lib/format";
import { useShop } from "@/lib/shop";
import { CartPanel } from "./cart";
import { Dialog, Notice } from "./dialog";
import { Logo } from "./marks";

const PLACES = [
  ["/", "Discover", "M4 11 12 4l8 7v9h-5v-6H9v6H4Z"],
  ["/genie", "Genie", "M4 5h16v11h-8l-5 4v-4H4Z"],
  ["/orders", "Orders", "M6 3h12v18l-3-2-3 2-3-2-3 2ZM9 8h6M9 12h6"],
  ["/settings", "Settings", "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4"],
] as const;

function Icon({ path }: { path: string }) {
  return (
    <svg viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" aria-hidden>
      <path d={path} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { cart, profile, swap, answerSwap } = useShop();
  const [cartOpen, setCartOpen] = useState(false);
  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;
  const active = (href: string) =>
    href === "/" ? path === "/" || path.startsWith("/restaurants") : path.startsWith(href);

  return (
    <div className="min-h-dvh pb-20 lg:pb-0">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-card focus:p-3"
      >
        Skip to content
      </a>
      <header className="bg-leaf-deep text-white">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-8 px-4 lg:px-6">
          <Link href="/" aria-label="Twiggy Genie home">
            <Logo light />
          </Link>
          <nav aria-label="Main" className="hidden h-full gap-1 lg:flex">
            {PLACES.map(([href, name]) => (
              <Link
                key={href}
                href={href}
                aria-current={active(href) ? "page" : undefined}
                className={`flex items-center border-b-4 px-4 pt-1 font-semibold ${
                  active(href) ? "border-turmeric" : "border-transparent hover:border-white/40"
                }`}
              >
                {name}
              </Link>
            ))}
          </nav>
          {profile && (
            <Link href="/settings" className="ml-auto truncate text-base hover:underline">
              {profile.name ? `${profile.name}, ` : ""}
              {profile.city}
            </Link>
          )}
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl gap-8 px-4 lg:grid-cols-[minmax(0,1fr)_21rem] lg:px-6">
        <main id="main" className="min-w-0 py-6">
          {children}
        </main>
        <aside aria-label="Your cart" className="hidden lg:block">
          <div className="sticky top-6 my-6 max-h-[calc(100dvh-3rem)] overflow-y-auto rounded-xl border border-line bg-card p-5">
            <h2 className="mb-3 text-xl font-bold">Your cart</h2>
            <CartPanel />
          </div>
        </aside>
      </div>

      <nav
        aria-label="Main, bottom"
        className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-5 border-t border-line bg-card pb-[env(safe-area-inset-bottom)] lg:hidden"
      >
        {PLACES.map(([href, name, icon]) => (
          <Link
            key={href}
            href={href}
            aria-current={active(href) ? "page" : undefined}
            className={`flex flex-col items-center py-2 text-sm ${
              active(href) ? "font-bold text-leaf" : "text-soft"
            }`}
          >
            <Icon path={icon} />
            {name}
          </Link>
        ))}
        <button
          type="button"
          onClick={() => setCartOpen(true)}
          aria-label={count ? `Cart, ${count} items, ${rupees(cart?.total ?? 0)}` : "Cart, empty"}
          className={`flex flex-col items-center py-2 text-sm ${count ? "bg-leaf font-bold text-white" : "text-soft"}`}
        >
          <Icon path="M3 5h3l2 11h10l2-8H7M9 20h.01M17 20h.01" />
          {count ? rupees(cart?.total ?? 0) : "Cart"}
        </button>
      </nav>

      {cartOpen && (
        <Dialog title="Your cart" side onClose={() => setCartOpen(false)}>
          <CartPanel onLeave={() => setCartOpen(false)} />
        </Dialog>
      )}
      {swap && (
        <Dialog title="Start a new cart?" onClose={() => void answerSwap(false)}>
          <p>
            Your cart has dishes from {cart?.restaurant?.name ?? "another restaurant"}. An order
            comes from one restaurant, so adding this dish means emptying it first.
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            <button
              type="button"
              className="button-main flex-1"
              onClick={() => void answerSwap(true)}
            >
              Empty and add
            </button>
            <button
              type="button"
              className="button-plain flex-1"
              onClick={() => void answerSwap(false)}
            >
              Keep my cart
            </button>
          </div>
        </Dialog>
      )}
      <Notice />
    </div>
  );
}
