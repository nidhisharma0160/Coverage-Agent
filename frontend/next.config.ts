import type { NextConfig } from "next";

// This dashboard is entirely client-fetched at runtime (reads from the
// local FastAPI API) — there is no static content to prerender/cache, so
// Next 16's experimental static-shell optimizations are unnecessary
// complexity here and are left off.
const nextConfig: NextConfig = {};

export default nextConfig;
