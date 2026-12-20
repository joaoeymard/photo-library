"use client";

import type { ComponentProps } from "react";
import { Dialog as RadixDialog } from "radix-ui";
import { cn } from "@/lib/utils";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input data-slot="input" className={cn("field", className)} {...props} />;
}

export function Card({ className, ...props }: ComponentProps<"section">) {
  return <section data-slot="card" className={cn("surface", className)} {...props} />;
}

export function Badge({ className, ...props }: ComponentProps<"span">) {
  return <span data-slot="badge" className={cn("badge", className)} {...props} />;
}

export const Dialog = RadixDialog.Root;
export const DialogTitle = RadixDialog.Title;
export const DialogDescription = RadixDialog.Description;
export const DialogClose = RadixDialog.Close;

export function DialogContent({ className, ...props }: ComponentProps<typeof RadixDialog.Content>) {
  return (
    <RadixDialog.Portal>
      <RadixDialog.Overlay className="dialog-overlay" />
      <RadixDialog.Content data-slot="dialog-content" className={cn("dialog-content", className)} {...props} />
    </RadixDialog.Portal>
  );
}
