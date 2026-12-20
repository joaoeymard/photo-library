import type { ComponentProps } from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "control",
  {
    variants: {
      variant: {
        default: "control-primary",
        outline: "control-outline",
        ghost: "control-ghost",
        destructive: "control-danger",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

export function Button({
  className,
  variant,
  asChild,
  ...props
}: ComponentProps<"button"> & VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  const Component = asChild ? Slot.Root : "button";
  return <Component {...(!asChild ? { type: "button" as const } : {})} data-slot="button" className={cn(buttonVariants({ variant }), className)} {...props} />;
}
