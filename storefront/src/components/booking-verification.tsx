"use client";

import Script from "next/script";
import { useEffect, useRef, useState } from "react";

type Widget = { render: (target: HTMLElement, options: Record<string, unknown>) => string;
  remove: (id: string) => void; reset: (id: string) => void };
declare global { interface Window { turnstile?: Widget } }

export function BookingVerification({ onToken }: { onToken: (value: string) => void }) {
  const element = useRef<HTMLDivElement>(null);
  const widget = useRef<string | null>(null);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const sitekey = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY;
  useEffect(() => {
    if (!ready || !sitekey || !element.current || !window.turnstile) return;
    widget.current = window.turnstile.render(element.current, { sitekey, action: "booking", size: "compact",
      "response-field": false, callback: (token: string) => { setFailed(false); onToken(token); },
      "expired-callback": () => onToken(""),
      "error-callback": () => { onToken(""); setFailed(true); },
    });
    return () => { if (widget.current && window.turnstile) window.turnstile.remove(widget.current); widget.current = null; };
  }, [ready, sitekey, onToken]);
  if (!sitekey) return <p role="alert" className="text-sm text-red-700">Online booking verification is unavailable. Contact the business to book.</p>;
  return <section aria-label="Booking verification">
    <Script id="booking-turnstile" src="https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit" onReady={() => setReady(true)} onError={() => setFailed(true)} />
    <div ref={element} />
    {failed && <p role="alert" className="mt-3 text-sm">Verification could not load. <button className="underline" type="button" onClick={() => { onToken(""); if (widget.current && window.turnstile) { setFailed(false); window.turnstile.reset(widget.current); } else window.location.reload(); }}>Retry verification</button></p>}
  </section>;
}
