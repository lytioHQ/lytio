import type { ComponentPropsWithoutRef, Ref } from "react";

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "ghost"
  | "danger"
  | "editorial"
  | "editorial-soft"
  | "editorial-outline";

export interface ButtonProps extends ComponentPropsWithoutRef<"button"> {
  variant?: ButtonVariant;
  ref?: Ref<HTMLButtonElement>;
}

const variantClasses: Record<ButtonVariant, string> = {
  primary:
    "bg-ink text-white hover:bg-ink-hover focus-visible:outline-accent",
  secondary:
    "bg-surface border border-border text-ink hover:bg-canvas focus-visible:outline-accent",
  ghost:
    "bg-transparent text-secondary hover:bg-canvas hover:text-ink focus-visible:outline-accent",
  danger:
    "bg-danger text-white hover:bg-danger-hover focus-visible:outline-danger",
  editorial:
    "border border-[#17314A] bg-[#17314A] text-[#FAF7EF] hover:bg-[#25425E] focus-visible:outline-[#B48A57]",
  "editorial-soft":
    "border border-[#CFC4B4] bg-[#FBF8F1] text-[#12263D] hover:bg-[#E8EFF3] focus-visible:outline-[#B48A57]",
  "editorial-outline":
    "border border-[#C79C66]/60 bg-white/[0.04] text-[#FAF7EF] hover:bg-white/[0.09] focus-visible:outline-white",
};

const baseClasses =
  "inline-flex h-11 items-center justify-center gap-2 rounded-control px-5 text-sm font-medium transition-colors duration-150 select-none disabled:pointer-events-none disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2";
export const buttonBaseClasses = baseClasses;
export const buttonVariantClasses = variantClasses;

export default function Button({
  variant = "primary",
  className = "",
  type = "button",
  ref,
  ...rest
}: ButtonProps) {
  return (
    <button
      ref={ref}
      type={type}
      className={`${baseClasses} ${variantClasses[variant]} ${className}`}
      {...rest}
    />
  );
}
