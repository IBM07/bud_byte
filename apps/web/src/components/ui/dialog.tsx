"use client";

import { X } from "lucide-react";
import { AlertDialog, Dialog } from "radix-ui";

import { cn } from "@/lib/cn";

const overlay = "dialog-overlay fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-(--scrim) p-4";
const panel = "dialog-content relative w-full max-w-md rounded-xl border border-border bg-surface p-6 shadow-lg outline-none";

/**
 * Modal dialog. The panel sits inside the overlay (Radix's scrollable-overlay
 * pattern), so centring needs no transform and the entrance animation can own it.
 * Focus is trapped and returned to the trigger by Radix.
 */
export function Modal({
  open,
  onOpenChange,
  title,
  description,
  children,
  className,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={overlay}>
          <Dialog.Content className={cn(panel, className)}>
            <Dialog.Title className="pr-10 text-[1.3125rem] font-bold">{title}</Dialog.Title>
            {description ? (
              <Dialog.Description className="mt-1.5 text-fg-muted">{description}</Dialog.Description>
            ) : (
              <Dialog.Description className="sr-only">{title}</Dialog.Description>
            )}
            <div className="mt-5">{children}</div>
            <Dialog.Close
              aria-label="Close"
              className="absolute right-3 top-3 grid size-11 cursor-pointer place-items-center rounded-md text-fg-muted hover:bg-surface-2 hover:text-fg"
            >
              <X className="size-5" aria-hidden="true" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/**
 * Confirmation for destructive actions (role="alertdialog"): no close-on-outside-click,
 * Cancel gets focus first so Enter never confirms by accident.
 */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  confirm,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: React.ReactNode;
  children?: React.ReactNode;
  /** The confirm button (rendered as AlertDialog.Action's child). */
  confirm: React.ReactNode;
}) {
  return (
    <AlertDialog.Root open={open} onOpenChange={onOpenChange}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className={overlay}>
          <AlertDialog.Content className={panel}>
            <AlertDialog.Title className="text-[1.3125rem] font-bold">{title}</AlertDialog.Title>
            <AlertDialog.Description className="mt-1.5 text-fg-muted">{description}</AlertDialog.Description>
            {children && <div className="mt-4">{children}</div>}
            <div className="mt-6 flex flex-wrap justify-end gap-2">
              <AlertDialog.Cancel className="inline-flex min-h-11 cursor-pointer items-center rounded-md border border-border bg-surface px-4 font-medium shadow-sm hover:bg-surface-2">
                Cancel
              </AlertDialog.Cancel>
              <AlertDialog.Action asChild>{confirm}</AlertDialog.Action>
            </div>
          </AlertDialog.Content>
        </AlertDialog.Overlay>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
