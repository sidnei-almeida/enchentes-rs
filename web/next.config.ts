import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactCompiler: true,
  devIndicators: false,
  agentRules: false,
  experimental: { agentUpgrade: false },
};

export default nextConfig;
