import type { NextConfig } from "next";

function hostFromUrl(value?: string) {
  if (!value) return undefined;
  try {
    return new URL(value).origin;
  } catch {
    return undefined;
  }
}

function buildCsp() {
  const apiOrigin = hostFromUrl(process.env.NEXT_PUBLIC_API_URL);
  const supabaseOrigin = hostFromUrl(process.env.NEXT_PUBLIC_SUPABASE_URL);
  const siteOrigin = hostFromUrl(process.env.NEXT_PUBLIC_SITE_URL || process.env.NEXT_PUBLIC_APP_URL);
  const connect = [
    "'self'",
    apiOrigin,
    supabaseOrigin,
    "https://*.supabase.co",
    "https://*.paystack.co",
    "https://api.paystack.co",
    "https://challenges.cloudflare.com",
  ].filter(Boolean);

  const directives = [
    "default-src 'self'",
    `base-uri 'self'`,
    `frame-ancestors 'none'`,
    `object-src 'none'`,
    `connect-src ${connect.join(" ")}`,
    `img-src 'self' data: blob: https://*.supabase.co https://*.r2.cloudflarestorage.com`,
    `script-src 'self' 'unsafe-inline' https://challenges.cloudflare.com https://js.paystack.co`,
    `style-src 'self' 'unsafe-inline'`,
    `font-src 'self' data:`,
    `frame-src https://challenges.cloudflare.com https://checkout.paystack.com`,
    `form-action 'self' ${siteOrigin || ""}`.trim(),
    `upgrade-insecure-requests`,
  ];

  return directives.join("; ");
}

const nextConfig: NextConfig = {
  serverExternalPackages: ["pdfjs-dist"],
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "*.r2.cloudflarestorage.com",
      },
      {
        protocol: "https",
        hostname: "*.supabase.co",
      },
    ],
  },
  async headers() {
    const headers = [
      { key: "Content-Security-Policy", value: buildCsp() },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
      { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
    ];

    if (process.env.NODE_ENV === "production") {
      headers.push({
        key: "Strict-Transport-Security",
        value: "max-age=31536000; includeSubDomains",
      });
    }

    return [
      {
        source: "/(.*)",
        headers,
      },
    ];
  },
};

export default nextConfig;
