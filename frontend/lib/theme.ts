"use client";

import { flushSync } from "react-dom";
import { useSyncExternalStore } from "react";

const CHANGED = "twiggy-theme-changed";
const isDark = () => document.documentElement.dataset.theme === "dark";
function subscribe(notify: () => void) {
  window.addEventListener(CHANGED, notify);
  return () => window.removeEventListener(CHANGED, notify);
}

export function useTheme() {
  const dark = useSyncExternalStore(subscribe, isDark, () => false);

  /** The new colours spread from the middle of the switch that was pressed. */
  function toggle(from: Element) {
    const root = document.documentElement;
    const box = from.getBoundingClientRect();
    root.style.setProperty("--x", `${box.x + box.width / 2}px`);
    root.style.setProperty("--y", `${box.y + box.height / 2}px`);
    const apply = () => {
      const next = isDark() ? "light" : "dark";
      root.dataset.theme = next;
      try {
        localStorage.setItem("twiggy_theme", next);
      } catch {
        // Storage can be switched off. The choice then lasts until the page is closed.
      }
      flushSync(() => window.dispatchEvent(new Event(CHANGED)));
    };
    if (document.startViewTransition) document.startViewTransition(apply);
    else apply();
  }
  return { dark, toggle };
}
