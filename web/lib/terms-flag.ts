/** Shared "this signed-in read needs the Terms gate" flag. */

type Listener = () => void;

let required = false;
const listeners = new Set<Listener>();

export function termsAreRequired(): boolean {
  return required;
}

export function markTermsRequired(): void {
  if (required) return;
  required = true;
  for (const listener of listeners) listener();
}

export function clearTermsRequired(): void {
  if (!required) return;
  required = false;
  for (const listener of listeners) listener();
}

export function subscribeTermsRequired(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
