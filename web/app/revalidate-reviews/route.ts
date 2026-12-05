import { revalidatePath, revalidateTag } from "next/cache";
import { REVALIDATE_HEADER, REVIEWS_LANDING_TAG, authorizeRevalidate } from "@/lib/reviews-public";

const QUIET = { "Cache-Control": "no-store" };

/** The cache drop is a POST. A read is a missing path. */
export function GET() {
  return new Response(null, { status: 404, headers: QUIET });
}

/** Drop the cached landing section. The secret is the header, from the server env. */
export async function POST(request: Request) {
  const expected = process.env.REVIEWS_REVALIDATE_SECRET || "";
  const decision = authorizeRevalidate(request.headers.get(REVALIDATE_HEADER), expected);
  if (decision === "missing") return new Response(null, { status: 404, headers: QUIET });
  if (decision === "refused") return new Response(null, { status: 401, headers: QUIET });
  revalidateTag(REVIEWS_LANDING_TAG, { expire: 0 });
  revalidatePath("/");
  revalidatePath("/reviews");
  return new Response(null, { status: 204, headers: QUIET });
}
