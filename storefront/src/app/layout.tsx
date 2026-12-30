import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { ReferralLinks, ReferralTag } from "@/components/referral";
import { MarketingTag } from "@/components/marketing-tag";
import { SITE_CONFIG } from "@/lib/site-config";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  metadataBase: new URL(SITE_CONFIG.SITE_URL),
  title: "typein | Book local services",
  description: "Book appointments and classes from local service businesses.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} h-full`}>
      <head>
        <ReferralTag />
        {process.env.VERCEL_ENV === "production" && <MarketingTag />}
      </head>
      <body className="min-h-full">{children}<ReferralLinks /></body>
    </html>
  );
}

