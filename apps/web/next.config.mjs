/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // PDF.js ships browser-only worker code; keep it out of the server bundle graph so the
  // reader page can still render on the server (the text mode does not need a canvas).
  webpack: (config, { isServer }) => {
    if (isServer) {
      config.resolve.alias = { ...config.resolve.alias, "pdfjs-dist": false };
    }
    return config;
  },
};

export default nextConfig;
