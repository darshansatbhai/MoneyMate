import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return {
      beforeFiles: [
        {
          source: '/',
          destination: '/landing.html',
        },
        {
          source: '/pages/Documentation',
          destination: '/pages/Documentation.html',
        },
        {
          source: '/pages/FAQ',
          destination: '/pages/FAQ.html',
        },
        {
          source: '/pages/Privacy',
          destination: '/pages/Privacy.html',
        },
        {
          source: '/pages/Terms',
          destination: '/pages/Terms.html',
        },
      ],
    };
  },
};

export default nextConfig;
