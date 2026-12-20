"use client";

export function TermsCheck({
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
    <div className="rio-hrm-field">
      <div className="rio-hrm-check rio-hrm-legal">
        <input
          id={id}
          name="terms"
          type="checkbox"
          checked={checked}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : undefined}
          onChange={(event) => onChange(event.target.checked)}
        />
        <span>
          <label htmlFor={id}>I agree to the </label>
          <a href="/terms" target="_blank" rel="noopener noreferrer">
            Terms
          </a>
          {" and "}
          <a href="/privacy" target="_blank" rel="noopener noreferrer">
            Privacy Policy
          </a>
          .
        </span>
      </div>
      {error ? (
        <p id={`${id}-error`} className="rio-hrm-note" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
