"use client";

import { useEffect, useRef } from "react";
import { useShop } from "@/lib/shop";

export function Notice() {
  const { notice, tell } = useShop();
  return (
    <div aria-live="polite" className="fixed inset-x-4 bottom-24 z-30 mx-auto max-w-md lg:bottom-6">
      {notice && (
        <div className="flex items-center gap-3 rounded-lg bg-ink p-4 text-white">
          <p className="flex-1">{notice}</p>
          <button type="button" className="underline" onClick={() => tell(null)}>
            Dismiss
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
  children: React.ReactNode;
}

/** The browser's own modal dialog: it traps focus, closes on Escape and restores focus. */
export function Dialog({ title, onClose, side = false, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  const place = side
    ? "ml-auto mr-0 my-0 h-dvh max-h-dvh w-full max-w-md"
    : "m-auto max-h-[92dvh] w-[calc(100%-1.5rem)] max-w-lg rounded-xl";
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => event.target === event.currentTarget && onClose()}
      className={`${place} overflow-y-auto bg-card p-0 text-ink backdrop:bg-ink/50`}
    >
      <div className="p-5">
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 className="text-2xl font-bold">{title}</h2>
          <button type="button" className="button-plain min-h-9 px-3 text-base" onClick={onClose}>
            Close
          </button>
        </div>
        {children}
      </div>
      {/* An open dialog covers the page's own notice. */}
      <Notice />
    </dialog>
  );
}
