"use client";

import { type ReactNode, useEffect, useRef } from "react";
import { useShop } from "@/lib/shop";
import { Icon } from "./icons";

export function Notice() {
  const { notice, tell } = useShop();
  return (
    <div
      aria-live="polite"
      className="fixed inset-x-4 bottom-26 z-40 mx-auto max-w-md bar:inset-x-auto bar:right-8 bar:bottom-8 bar:w-96"
    >
      {notice && (
        <div className="slide flex items-start gap-3 rounded-2xl bg-ember p-4 pl-5 text-tofu">
          <p className="flex-1 text-xl leading-tight font-bold">{notice}</p>
          <button type="button" aria-label="Dismiss" onClick={() => tell(null)}>
            <Icon name="close" />
          </button>
        </div>
      )}
    </div>
  );
}

interface Props {
  title: string;
  onClose: () => void;
  side?: boolean;
  children: ReactNode;
}

/** The browser's own modal dialog: it traps focus, closes on Escape and restores focus. */
export function Dialog({ title, onClose, side = false, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  function leave() {
    const dialog = ref.current;
    if (!dialog || dialog.dataset.closing) return;
    dialog.dataset.closing = "true";
    const moving = dialog.getAnimations().map((a) => a.finished);
    void Promise.allSettled(moving).then(onClose);
  }

  const place = side
    ? "sheet mr-0 ml-auto my-0 h-dvh max-h-dvh w-full max-w-lg"
    : "pop m-auto max-h-[94dvh] w-[calc(100%-1.5rem)] max-w-xl rounded-3xl";
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        leave();
      }}
      onClick={(event) => event.target === event.currentTarget && leave()}
      className={`${place} overflow-y-auto overscroll-contain bg-page p-0 text-ink`}
    >
      <div className="px-5 py-5 sm:px-8 sm:py-7">
        <div className="mb-5 flex items-center justify-between gap-4">
          <h2 className="text-3xl">{title}</h2>
          <button
            type="button"
            aria-label="Close"
            className="grid size-11 shrink-0 place-items-center rounded-full bg-paper transition-colors hover:bg-yolk hover:text-matcha"
            onClick={leave}
          >
            <Icon name="close" />
          </button>
        </div>
        {children}
      </div>
      {/* An open dialog covers the page's own notice. */}
      <Notice />
    </dialog>
  );
}
