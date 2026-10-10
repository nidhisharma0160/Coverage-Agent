import type { NextConfig } from "next";

// This dashboard is entirely client-fetched at runtime (reads from the
// FastAPI read API) — there is no server-rendered content, so static
// export (Phase 6: AWS Amplify Hosting, manual zip deploy, no Node.js
// server) is a clean fit. The one dynamic route (cases/[apptId]) declares
// generateStaticParams() for exactly the three approved demo scenarios —
// see that file's comment — which is what makes `output: "export"` valid
// for a route whose data isn't known at build time otherwise.
// images.unoptimized: no next/image usage exists in this app today, but
// static export requires this if one is ever added, since there is no
// server to run the image optimizer.
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  trailingSlash: true,
};

export default nextConfig;
