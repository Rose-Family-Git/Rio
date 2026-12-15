import { cookies } from "next/headers";
import { connection } from "next/server";
import { AboutView } from "@/components/AboutView";
import { JsonLd } from "@/components/JsonLd";
import { ABOUT_SESSION_COOKIE, aboutHostedSession } from "@/lib/about-nav";
import { publicJsonLd, publicMetadata } from "@/lib/public-meta";

export const metadata = publicMetadata("/about");

// The session cookie is request data. Block so the signed-in nav is in the first HTML.
export const instant = false;

export default async function Page() {
  await connection();
  const jar = await cookies();
  const signedIn = aboutHostedSession(jar.get(ABOUT_SESSION_COOKIE)?.value);
  return (
    <>
      <JsonLd data={publicJsonLd("/about")} />
      <AboutView signedIn={signedIn} />
    </>
  );
}
