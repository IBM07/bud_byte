"use client";

import { X } from "lucide-react";
import { Toast as RadixToast } from "radix-ui";
import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";

import { cn } from "@/lib/cn";

type ToastInput = {
  title: string;
  description?: string;
  tone?: "neutral" | "danger";
  /** e.g. { label: "Undo", onClick } — the main reason toasts exist in BudByte. */
  action?: { label: string; onClick: () => void };
  /** Runs once when the toast goes away for any reason: timeout, dismiss, replaced, or its action. */
  onClose?: () => void;
};
type ToastItem = ToastInput & { id: number; open: boolean };

/** Lets the caller close the toast itself, e.g. when its Undo can no longer work. */
export type ToastHandle = { dismiss: () => void };

const ToastContext = createContext<((t: ToastInput) => ToastHandle) | null>(null);

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside <ToastProvider>");
  return ctx;
}

let nextId = 1;

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  // Toasts still showing, by id, with the callback to run when they go.
  const closers = useRef(new Map<number, () => void>());
  const finish = useCallback((id: number) => {
    const done = closers.current.get(id);
    closers.current.delete(id);
    done?.();
  }, []);

  const closeById = useCallback(
    (id: number) => {
      finish(id);
      setItems((prev) => prev.map((p) => (p.id === id ? { ...p, open: false } : p)));
    },
    [finish],
  );

  const toast = useCallback(
    (t: ToastInput): ToastHandle => {
      // One toast at a time keeps it calm: a new one replaces the old.
      for (const id of [...closers.current.keys()]) finish(id);
      const id = nextId++;
      if (t.onClose) closers.current.set(id, t.onClose);
      setItems((prev) => [...prev.map((p) => ({ ...p, open: false })), { ...t, id, open: true }]);
      return { dismiss: () => closeById(id) };
    },
    [finish, closeById],
  );

  const close = closeById;
  const remove = (id: number) => setItems((prev) => prev.filter((p) => p.id !== id));

  const value = useMemo(() => toast, [toast]);

  return (
    <ToastContext.Provider value={value}>
      <RadixToast.Provider duration={6000} swipeDirection="down">
        {children}
        {items.map((t) => (
          <RadixToast.Root
            key={t.id}
            open={t.open}
            onOpenChange={(open) => (open ? undefined : close(t.id))}
            onAnimationEnd={() => !t.open && remove(t.id)}
            className={cn(
              "toast flex items-center gap-3 rounded-lg border border-border bg-fg px-4 py-3 text-bg shadow-lg",
              t.tone === "danger" && "border-danger bg-danger text-white dark:text-bg",
            )}
          >
            <div className="min-w-0 flex-1">
              <RadixToast.Title className="font-medium">{t.title}</RadixToast.Title>
              {t.description && (
                <RadixToast.Description className="text-[0.875rem] opacity-80">{t.description}</RadixToast.Description>
              )}
            </div>
            {t.action && (
              <RadixToast.Action
                altText={t.action.label}
                onClick={t.action.onClick}
                className="min-h-9 cursor-pointer rounded-md px-3 font-semibold underline-offset-4 hover:underline"
              >
                {t.action.label}
              </RadixToast.Action>
            )}
            <RadixToast.Close aria-label="Dismiss" className="grid size-9 cursor-pointer place-items-center rounded-md opacity-70 hover:opacity-100">
              <X className="size-4" aria-hidden="true" />
            </RadixToast.Close>
          </RadixToast.Root>
        ))}
        <RadixToast.Viewport className="fixed inset-x-4 bottom-24 z-[60] mx-auto flex max-w-md flex-col gap-2 outline-none md:bottom-6" />
      </RadixToast.Provider>
    </ToastContext.Provider>
  );
}
