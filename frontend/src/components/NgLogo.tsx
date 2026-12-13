"use client";

import { useId } from "react";

interface NgLogoProps {
  size?: number;
  showWordmark?: boolean;
  className?: string;
}

export function NgLogo({ size = 28, showWordmark = true, className = "" }: NgLogoProps) {
  const maskId = useId();

  return (
    <span className={`group inline-flex items-center gap-2.5 select-none ${className}`}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 36 36"
        fill="none"
        aria-hidden="true"
        className="shrink-0 transition-transform duration-150 ease-out group-hover:scale-[1.03]"
      >
        <defs>
          <mask id={maskId}>
            <rect width="36" height="36" fill="#FFFFFF" />
            {/* Negative-space N carved directly out of the solid block */}
            <path
              d="M6.5 27.5V8.5H10.2L14.5 19.3V8.5H17.6V27.5H13.9L9.6 16.7V27.5H6.5Z"
              fill="#000000"
            />
            {/* Negative-space G carved directly out of the solid block */}
            <path
              d="M20 8.5H29.5V11.8H23.3V24.2H26.3V19.4H24.2V16.4H29.5V27.5H20V8.5Z"
              fill="#000000"
            />
          </mask>
        </defs>
        <rect
          x="2"
          y="2"
          width="32"
          height="32"
          rx="7"
          fill="currentColor"
          mask={`url(#${maskId})`}
        />
        <rect
          x="24.2"
          y="16.4"
          width="5.3"
          height="2.8"
          rx="0.5"
          style={{ fill: "var(--accent)" }}
        />
      </svg>

      {showWordmark ? (
        <span className="hidden text-[15px] font-semibold tracking-[-0.03em] text-[var(--ink-primary)] sm:inline">
          NegSpace
        </span>
      ) : null}
    </span>
  );
}
