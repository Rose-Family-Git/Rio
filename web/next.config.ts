import type { NextConfig } from "next";

import { apiProxyRewrites } from "./lib/deploy-proxy";
import { privateNoStoreRoutes } from "./lib/private-cache";
import { documentSecurityRoutes } from "./lib/security-headers";
import { staticAssetHeaders } from "./lib/static-cache";

const nextConfig: NextConfig = {
  /* config options here */
  distDir: process.env.RIO_NEXT_DIST_DIR || ".next",
  cacheComponents: true,
  partialPrefetching: true,
  async rewrites() {
    return apiProxyRewrites(process.env.RIO_API_ORIGIN);
  },
  async headers() {
    return [
      {
        source: "/api/:path*",
        headers: [{ key: "Cache-Control", value: "private, no-store" }],
      },
      ...staticAssetHeaders(),
      ...privateNoStoreRoutes(),
      ...documentSecurityRoutes(process.env.NODE_ENV !== "production"),
    ];
  },
};

export default nextConfig;
