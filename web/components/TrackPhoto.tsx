import { LCP_IMAGE } from "@/lib/lcp-image";

/** Full-bleed track photo used on the signed-out public pages. */
export function TrackPhoto({
  className = "rio-splash-photo",
  priority = false,
}: {
  className?: string;
  priority?: boolean;
}) {
  return (
    <picture className="rio-splash-picture">
      <source srcSet={LCP_IMAGE.srcSet} sizes={LCP_IMAGE.sizes} type={LCP_IMAGE.type} />
      <source srcSet={LCP_IMAGE.jpgSrcSet} sizes={LCP_IMAGE.sizes} />
      <img
        className={className}
        src={priority ? LCP_IMAGE.src : LCP_IMAGE.jpgSrc}
        width={LCP_IMAGE.width}
        height={LCP_IMAGE.height}
        alt=""
        fetchPriority={priority ? "high" : "low"}
      />
    </picture>
  );
}
