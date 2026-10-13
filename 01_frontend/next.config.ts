import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Hidden for the Sprint 1 demo (a screenshare): Next's dev indicator sits bottom-left on
  // every page. A page that calls console.error still brings it back as a red "Issue" pill,
  // so the authentication pages log Clerk's refusals as warnings. Remove this line after the
  // demo.
  devIndicators: false,
};

export default nextConfig;
