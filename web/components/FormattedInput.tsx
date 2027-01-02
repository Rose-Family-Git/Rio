"use client";

import type { InputHTMLAttributes } from "react";
import { formatInputMode, formatInputValue, type FormatKind } from "@/lib/formatted-input";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "onChange" | "value"> & {
  kind: FormatKind;
  value: string;
  onValueChange: (value: string) => void;
};

export function FormattedInput({ kind, value, onValueChange, onPaste, ...rest }: Props) {
  return (
    <input
      {...rest}
      inputMode={formatInputMode(kind)}
      autoComplete={rest.autoComplete ?? "off"}
      value={value}
      onPaste={(event) => {
        onPaste?.(event);
        if (event.defaultPrevented) return;
        const text = event.clipboardData.getData("text");
        event.preventDefault();
        onValueChange(formatInputValue(text, kind, value));
      }}
      onChange={(event) => {
        onValueChange(formatInputValue(event.target.value, kind, value));
      }}
    />
  );
}
