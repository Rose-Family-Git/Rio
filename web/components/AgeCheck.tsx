"use client";

import { AGE_LABEL } from "@/lib/legal";

export function AgeCheck({
  id,
  checked,
  onChange,
  error,
}: {
  id: string;
  checked: boolean;
  onChange: (next: boolean) => void;
  error?: string;
}) {
  return (
    <div className="rio-auth-field">
      <div className="rio-legal-check">
        <input
          id={id}
          name="age"
          type="checkbox"
          checked={checked}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : undefined}
          onChange={(event) => onChange(event.target.checked)}
        />
        <span>
          <label htmlFor={id}>{AGE_LABEL}</label>
        </span>
      </div>
      {error ? (
        <p id={`${id}-error`} className="rio-field-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
