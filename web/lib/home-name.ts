/** Greeting and plan title on Home. A blank name uses the unnamed lines. */

export function homeGreeting(name: string): string {
  const text = name.trim();
  if (!text) return "Welcome back";
  return `Hey, ${text}`;
}

export function homePlanTitle(name: string): string {
  const text = name.trim();
  if (!text) return "Your plan";
  return `${text}'s plan`;
}
