import Link from "next/link";
import { ArrowUpRight, Menu } from "lucide-react";

import { SITE_CONFIG } from "@/lib/site-config";

const links = [
  { label: "Home", href: "/" },
  { label: "Pricing", href: "/pricing" },
  { label: "Contact", href: "/contact" },
];

export function SiteHeader() {
  return (
    <header className="site-header">
      <a className="site-skip-link" href="#main-content">Skip to content</a>
      <div className="site-container site-header-inner">
        <Link href="/" className="site-wordmark" aria-label="typein home">
          <span className="site-mark" aria-hidden="true">t<span>.</span></span>
          <span>{SITE_CONFIG.TRADE_NAME}</span>
        </Link>
        <nav className="site-desktop-nav" aria-label="Main navigation">
          {links.map((link) => <Link key={link.href} href={link.href}>{link.label}</Link>)}
        </nav>
        <a className="site-header-cta" href={SITE_CONFIG.SIGNUP_URL}>
          Start free trial
          <ArrowUpRight aria-hidden="true" size={16} />
        </a>
        <details className="site-mobile-nav">
          <summary aria-label="Open navigation"><Menu aria-hidden="true" size={22} /></summary>
          <nav aria-label="Mobile navigation">
            {links.map((link) => <Link key={link.href} href={link.href}>{link.label}</Link>)}
            <a href={SITE_CONFIG.SIGNUP_URL}>Start free trial</a>
          </nav>
        </details>
      </div>
    </header>
  );
}
