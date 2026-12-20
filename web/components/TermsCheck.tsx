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
    <div className="rio-auth-field">
      <div className="rio-legal-check">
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
        <p id={`${id}-error`} className="rio-field-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
