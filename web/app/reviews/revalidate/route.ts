import { revalidatePath } from "next/cache";
import { timingSafeEqual } from "node:crypto";

/** Drop a cached public render. The secret stays on the server. */
export function GET() {
  return new Response(null, { status: 404 });
}

export async function POST(request: Request) {
  const expected = (process.env.REVIEWS_REVALIDATE_SECRET || "").trim();
  if (!expected) return new Response(null, { status: 404 });
  const header = request.headers.get("authorization") || "";
  const token = header.slice(0, 7).toLowerCase() === "bearer " ? header.slice(7).trim() : "";
  if (!sameSecret(token, expected)) return new Response(null, { status: 401 });
  revalidatePath("/reviews");
  return new Response(null, { status: 204 });
}

function sameSecret(got: string, expected: string): boolean {
  const left = Buffer.from(got);
  const right = Buffer.from(expected);
  if (left.length === 0 || left.length !== right.length) return false;
  return timingSafeEqual(left, right);
}
