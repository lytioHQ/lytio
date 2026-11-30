import type { HTMLAttributes } from "react";

export type CardVariant =
  | "default"
  | "subtle"
  | "interactive"
  | "highlighted"
  | "muted"
  | "dark"
  | "editorial"
  | "editorial-dark"
  | "editorial-blue"
  | "editorial-green";
export type CardPadding = "none" | "sm" | "md" | "lg";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  padding?: CardPadding;
  variant?: CardVariant;
}

const variantClasses: Record<CardVariant, string> = {
  default: "bg-surface border border-border rounded-card shadow-[0_1px_2px_rgba(0,0,0,0.04)]",
  subtle: "bg-canvas border border-border rounded-card",
  interactive:
    "bg-surface border border-border rounded-card shadow-[0_1px_2px_rgba(0,0,0,0.04)] cursor-pointer transition-all duration-150 hover:-translate-y-0.5 hover:border-secondary/30 hover:shadow-[0_4px_16px_rgba(0,0,0,0.08)]",
  highlighted: "bg-accent-soft border border-accent/20 rounded-card",
  muted: "bg-muted border border-border rounded-card",
  dark: "bg-ink border border-ink rounded-card text-white",
  editorial: "border border-[#CFC4B4] bg-[#FFFDF9] rounded-card shadow-[0_2px_18px_rgba(18,38,61,0.06)]",
  "editorial-dark": "border border-[#B48A57]/35 bg-[#0A1834] rounded-card text-[#FAF7EF]",
  "editorial-blue": "border border-[#AFC3CD] bg-[#F7FAFB] rounded-card",
  "editorial-green": "border border-[#C6D3C8] bg-[#F4F8F4] rounded-card",
};

const paddingClasses: Record<CardPadding, string> = {
  none: "",
  sm: "p-4",
  md: "p-6",
  lg: "p-8",
};

export default function Card({
  variant = "default",
  padding = "md",
  className = "",
  children,
  ...rest
}: CardProps) {
  return (
    <div
      className={`${variantClasses[variant]} ${paddingClasses[padding]} ${className}`}
      {...rest}
    >
      {children}
    </div>
  );
}
