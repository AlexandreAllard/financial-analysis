import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  serverRuntimeConfig: {},
  publicRuntimeConfig: {},
  // For Next 15, dev server respects -H/-p. As a fallback, set hostname/port envs.
  experimental: {},
};

export default nextConfig;
