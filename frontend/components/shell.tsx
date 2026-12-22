"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useShop } from "@/lib/shop";
import { useTheme } from "@/lib/theme";
import { CUISINE_DISH, CUISINES } from "@/lib/types";
import { CartPanel } from "./cart";
import { Dialog, Notice } from "./dialog";
import { Icon } from "./icons";
import { Logo } from "./marks";
import { Plate } from "./plate";
import type { Tone } from "./stage";

const PLACES = [
  ["/", "Discover", "plate"],
  ["/genie", "Genie", "chat"],
  ["/orders", "Orders", "slip"],
  ["/settings", "Settings", "dials"],
] as const;

function toneOf(path: string): Tone {
  if (path.startsWith("/restaurants")) return "ember";
  if (path.startsWith("/genie")) return "yolk";
  if (path === "/orders" || path === "/settings") return "paper";
  return "matcha";
}

function isAt(path: string, href: string) {
  return href === "/" ? path === "/" || path.startsWith("/restaurants") : path.startsWith(href);
}

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { cart, cartOpen, setCartOpen, swap, answerSwap } = useShop();
  return (
    <div className="mx-auto min-h-dvh max-w-[100rem] p-2 pb-32 sm:p-3 sm:pb-32 bar:pb-12">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-50 focus:rounded-full focus:bg-tofu focus:px-5 focus:py-3 focus:text-matcha"
      >
        Skip to content
      </a>
      <Toolbar tone={toneOf(path)} path={path} />
      <main id="main">{children}</main>
      <BottomBar path={path} />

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
          <div className="mt-6 flex flex-wrap gap-3">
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

const ROUND =
  "grid size-10 shrink-0 place-items-center rounded-full bg-(--knob,#fff4e6) text-(--knob-ink,#023820)";
const LABELLED =
  "flex items-center gap-2 rounded-full p-1 transition-colors hover:bg-tofu hover:text-matcha";

/** Floats over the stage in the stage's own colour, and stays solid when the page scrolls under. */
function Toolbar({ tone, path }: { tone: Tone; path: string }) {
  const { profile, cart, setCartOpen } = useShop();
  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;
  const look =
    tone === "ember"
      ? "bg-matcha text-tofu border-matcha"
      : "bg-(--stage) text-(--stage-ink) border-[color-mix(in_srgb,var(--stage-ink)_30%,transparent)]";
  const link = "flex h-10 items-center gap-1 rounded-full px-4 transition-colors";
  const over = "hover:bg-tofu hover:text-matcha";
  return (
    <header
      data-tone={tone}
      className="pointer-events-none fixed inset-x-0 top-5 z-30 mx-auto max-w-[100rem] px-5 sm:top-6 sm:px-8"
    >
      <div
        className={`pointer-events-auto grid grid-cols-[1fr_auto] items-center rounded-full border-2 py-1.5 pr-1.5 pl-5 text-lg leading-none font-semibold transition-colors duration-500 bar:grid-cols-[1fr_auto_1fr] ${look}`}
      >
        <Link href="/" aria-label="Twiggy Genie home" className="w-fit pt-1">
          <Logo />
        </Link>
        <nav aria-label="Main" className="hidden items-center bar:flex">
          <Link
            href="/"
            aria-current={isAt(path, "/") ? "page" : undefined}
            className={`${link} ${over} aria-[current]:underline aria-[current]:decoration-yolk aria-[current]:decoration-[3px] aria-[current]:underline-offset-8`}
          >
            Discover
          </Link>
          <Cuisines className={`${link} ${over}`} />
          {PLACES.slice(2).map(([href, name]) => (
            <Link
              key={href}
              href={href}
              aria-current={isAt(path, href) ? "page" : undefined}
              className={`${link} ${over} aria-[current]:underline aria-[current]:decoration-yolk aria-[current]:decoration-[3px] aria-[current]:underline-offset-8`}
            >
              {name}
            </Link>
          ))}
        </nav>
        <div className="flex items-center justify-end gap-1 sm:gap-2">
          {profile && (
            <Link
              href="/settings"
              aria-label={`${profile.city}, change your city`}
              className={`${LABELLED} hidden pr-3 min-[80rem]:flex`}
            >
              <span className={ROUND}>
                <Icon name="pin" className="size-5" />
              </span>
              {profile.city}
            </Link>
          )}
          <ThemeSwitch />
          <button
            type="button"
            className={`${LABELLED} pr-3`}
            aria-label={count ? `Cart, ${count} ${count === 1 ? "item" : "items"}` : "Cart, empty"}
            onClick={() => setCartOpen(true)}
          >
            <span key={count} className={`${ROUND} ${count ? "bump" : ""}`}>
              <Icon name="bag" className="size-5" />
            </span>
            <span className="tabular-nums">
              <span className="hidden sm:inline">Cart </span>({count})
            </span>
          </button>
          <Link
            href="/genie"
            className="condensed hidden h-11 items-center rounded-full bg-(--knob,#fff4e6) px-5 pt-0.5 text-xl text-(--knob-ink,#023820) transition-colors hover:bg-ember hover:text-tofu bar:flex"
          >
            Ask Genie
          </Link>
        </div>
      </div>
    </header>
  );
}

export function ThemeSwitch() {
  const { dark, toggle } = useTheme();
  return (
    <button
      type="button"
      role="switch"
      aria-checked={dark}
      aria-label="Dark mode"
      title={dark ? "Switch to light mode" : "Switch to dark mode"}
      className={`${ROUND} transition-colors hover:bg-yolk`}
      onClick={(e) => toggle(e.currentTarget)}
    >
      <span key={String(dark)} className="slide">
        <Icon name={dark ? "moon" : "sun"} className="size-5" />
      </span>
    </button>
  );
}

function Cuisines({ className }: { className: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (e: Event) => !ref.current?.contains(e.target as Node) && setOpen(false);
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", key);
    };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-expanded={open}
        className={className}
        onClick={() => setOpen(!open)}
      >
        Cuisines
        <Icon
          name="down"
          className={`size-4 transition-transform duration-200 ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open && (
        <ul className="menu-drop absolute top-[calc(100%+1.25rem)] left-1/2 -ml-60 grid w-120 grid-cols-2 gap-1 rounded-3xl bg-paper p-3 text-ink">
          {CUISINES.map((cuisine) => (
            <li key={cuisine}>
              <Link
                href={`/?cuisine=${encodeURIComponent(cuisine)}#restaurants`}
                className="turns flex items-center gap-3 rounded-2xl p-2 transition-colors hover:bg-yolk hover:text-matcha"
                onClick={() => setOpen(false)}
              >
                <Plate name={CUISINE_DISH[cuisine]} className="plate size-12" />
                {cuisine}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function BottomBar({ path }: { path: string }) {
  return (
    <nav
      aria-label="Main, bottom"
      className="fixed inset-x-0 bottom-[max(0.75rem,env(safe-area-inset-bottom))] z-30 mx-auto grid w-[calc(100%-1.5rem)] max-w-md grid-cols-4 rounded-full border-2 border-[#fff4e63d] bg-matcha p-1.5 text-tofu bar:hidden"
    >
      {PLACES.map(([href, name, icon]) => (
        <Link
          key={href}
          href={href}
          aria-current={isAt(path, href) ? "page" : undefined}
          className="flex flex-col items-center rounded-full pt-1.5 pb-1 text-base leading-tight font-semibold transition-colors duration-300 aria-[current]:bg-yolk aria-[current]:text-matcha"
        >
          <Icon name={icon} />
          {name}
        </Link>
      ))}
    </nav>
  );
}
