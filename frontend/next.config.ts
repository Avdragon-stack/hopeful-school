import type { NextConfig } from "next";

const development = process.env.NODE_ENV !== "production";
const contentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${development ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  "connect-src 'self'",
  "media-src 'self' blob:",
  "frame-src 'none'",
  "frame-ancestors 'none'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "manifest-src 'self'",
  "worker-src 'self' blob:",
].join("; ");

const noIndexRoutes = [
  "/api/:path*", "/login", "/signup", "/onboarding", "/forgot-password", "/reset-password",
  "/verify-email", "/student-activation", "/dashboard/:path*", "/students/:path*",
  "/admissions/:path*", "/approvals/:path*", "/attendance/:path*", "/control-center/:path*",
  "/digital-id/:path*", "/finance/:path*", "/gate/:path*", "/guardian-consent/:path*",
  "/photo-reviews/:path*", "/staff/:path*", "/academics/:path*", "/timetable/:path*",
  "/exams/:path*", "/assignments/:path*", "/communication/:path*", "/library/:path*",
  "/transport/:path*", "/inventory/:path*", "/reports/:path*", "/settings/:path*",
];

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  agentRules: false,
  experimental: { optimizePackageImports: ["lucide-react"], agentUpgrade: false },
  async headers() {
    return [
      {source:"/(.*)",headers:[
        {key:"X-Content-Type-Options",value:"nosniff"},
        {key:"X-Frame-Options",value:"DENY"},
        {key:"Referrer-Policy",value:"strict-origin-when-cross-origin"},
        {key:"Permissions-Policy",value:"camera=(self), microphone=(), geolocation=(), payment=()"},
        {key:"Cross-Origin-Opener-Policy",value:"same-origin"},
        {key:"Cross-Origin-Resource-Policy",value:"same-origin"},
        {key:"X-Permitted-Cross-Domain-Policies",value:"none"},
        {key:"Content-Security-Policy",value:contentSecurityPolicy},
      ]},
      ...noIndexRoutes.map(source=>({source,headers:[
        {key:"X-Robots-Tag",value:"noindex, nofollow, noarchive"},
      ]})),
    ];
  },
};
export default nextConfig;
