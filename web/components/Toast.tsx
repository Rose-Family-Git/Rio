import { feedbackSurface } from "@/lib/feedback";

/** A finished action. It does not ask a question and it does not block the page. */
export function Toast({ text }: { text: string }) {
  const line = text.trim();
  if (!line || feedbackSurface("done") !== "toast") return null;
  return (
    <p className="rio-toast" role="status" data-surface="toast">
      {line}
    </p>
  );
}
