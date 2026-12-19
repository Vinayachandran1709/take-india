import Link from "next/link";
import { ArrowRight, ArrowUpRight, Check, ChevronDown, Flower2, HeartPulse, Menu, Music2, Paintbrush, Scissors, Stethoscope } from "lucide-react";
import type { ReactNode } from "react";
import { SiteFooter } from "@/components/site-footer";
import { publicMetadata, SITE_CONFIG } from "@/lib/site-config";
import { HeroDemo } from "@/components/home/hero-demo";
import { HomeVideo } from "@/components/home/home-video";
import { Advance, AgendaSlip, bookingScreens, Chats, Desk, Formats, Policy, StudioCard, Updates } from "@/components/home/mockups";
import { audiences, faqs, homeDescription, homeHeadline, included, principles, setup } from "@/components/home/home-content";
import s from "@/components/home/home.module.css";

export const metadata = publicMetadata(homeHeadline, homeDescription, "/");

const structuredData = [
  { "@context": "https://schema.org", "@type": "Organization", name: SITE_CONFIG.TRADE_NAME, legalName: SITE_CONFIG.LEGAL_NAME, url: SITE_CONFIG.SITE_URL, email: SITE_CONFIG.EMAIL, telephone: SITE_CONFIG.PHONE },
  { "@context": "https://schema.org", "@type": "SoftwareApplication", name: SITE_CONFIG.TRADE_NAME, url: SITE_CONFIG.SITE_URL, applicationCategory: "BusinessApplication", operatingSystem: "Web", description: homeDescription },
];
const { monthlyInr, trialDays } = SITE_CONFIG.PRICING;
const audienceIcons = [Scissors, Paintbrush, Flower2, Stethoscope, HeartPulse, Music2];

function TrialLink() {
  return <a className={s.primary} href={SITE_CONFIG.SIGNUP_URL}>Start free trial <ArrowUpRight aria-hidden="true" size={18}/></a>;
}
function HomeHeader() {
  const navigation = <><a href="#how-it-works">How it works</a><a href="#product-film">Watch film</a><a href="#pricing">Pricing</a><Link href="/contact">Contact</Link></>;
  return <header className={s.header}>
    <a className="site-skip-link" href="#main-content">Skip to content</a>
    <div className={s.headerInner}>
      <Link href="/" className="site-wordmark" aria-label="typein home"><span className={s.brandMark} aria-hidden="true">t<span>.</span></span>{SITE_CONFIG.TRADE_NAME}</Link>
      <nav className={s.desktopNav} aria-label="Main navigation">{navigation}</nav>
      <div className={s.navEnd}><TrialLink/><details className={s.mobileNav}><summary aria-label="Navigation menu"><Menu size={21}/></summary><nav aria-label="Mobile navigation">{navigation}</nav></details></div>
    </div>
  </header>;
}
function Feature({ title, text, sage = false, children }: { title: string; text: string; sage?: boolean; children: ReactNode }) {
  return <section className={sage ? s.sageSection : s.section}><div className={s.wrap}>
    <div className={s.intro}><h2>{title}</h2><p>{text}</p></div>{children}
  </div></section>;
}
export default function HomePage() {
  return <><div className={s.home}><HomeHeader/><main id="main-content">
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData).replace(/</g, "\\u003c") }}/>
    <section className={s.hero}><div className={s.wrap}>
      <h1>{homeHeadline}</h1>
      <p className={s.lede}>Manage your entire business with WhatsApp and your typein dashboard. Customers can find your store in a chat, on Instagram or on Google and book in their browser.</p>
      <div className={s.actions}><TrialLink/><a className={s.secondary} href="#pricing">See pricing</a></div>
      <p className={s.note}>{trialDays} days free. No card needed.</p>
      <HeroDemo screens={bookingScreens()} studioCard={<StudioCard/>} agenda={<AgendaSlip/>}/>
      <ul className={s.verticals} aria-label="Businesses you can set up on typein">{audiences.map(([name]) => <li key={name}>{name}</li>)}</ul>
    </div></section>

    <Feature sage title="Ten messages for one booking? Not anymore." text="When someone asks “Is Saturday free?”, your store already has the answer. They can check your prices and choose a time while you look after the person in your chair."><Chats/></Feature>

    <section id="how-it-works" className={s.section}><div className={s.filmLayout}>
      <div className={s.filmCopy}><h2>Set up once.<br/>Share it everywhere.</h2><ol className={s.steps}>
        {setup.map(([label, detail]) => <li key={label}><div><h3>{label}</h3><p>{detail}</p></div></li>)}
      </ol></div><HomeVideo/>
    </div></section>

    <Feature sage title="A store for appointments and classes." text="Let customers choose a professional for an appointment or a place in a class. Each has its own availability.">
      <Formats/><ul className={s.inlineList}>{["Seat limits for every class","Staff and teacher schedules","Holidays and one-off changes"].map(item => <li key={item}><Check size={16}/>{item}</li>)}</ul>
    </Feature>
    <Feature title="Your day, sorted before you open." text="See today’s and tomorrow’s bookings, add someone who called or walked in, and mark who attended."><Desk/></Feature>
    <Feature sage title="Customers reschedule themselves. On your terms." text="Choose one cutoff for changes. Customers can open their booking confirmation to cancel or choose another available time before the deadline. After that, they contact you."><Policy/></Feature>
    <Feature title="Take an advance straight to your UPI." text="For a bridal trial or a longer session, request an advance. The customer has 30 minutes to pay and tell you they’ve paid. You check your UPI app to confirm receipt. Other services can stay pay-at-venue."><Advance/></Feature>
    <Feature sage title="Booking updates on WhatsApp, sent for you." text="Customers who opt in can receive confirmations and changes from typein’s number, with your business named in the message. Customers can manage their visit from the confirmation or return to your store after a cancellation."><Updates/></Feature>

    <section className={s.section} aria-labelledby="return-visits"><div className={s.editorial}>
      <h2 id="return-visits">Give customers a reason to come back.</h2>
      <div className={s.followUp}><h3>Planned customer follow-ups</h3>
        <p>After a haircut, ask how it went. When it’s time for the next trim, send a WhatsApp reminder to book again. After a class, invite a student to leave an honest Google review.</p>
        <p>These feedback messages, repeat-visit reminders and automated review requests are planned for a future release.</p>
      </div>
    </div></section>

    <section className={s.sageSection}><div className={s.editorial}><h2>Made for businesses that run on bookings.</h2><ul className={s.trades}>{audiences.map(([name, detail], i) => {
      const Icon = audienceIcons[i];
      return <li key={name}><Icon aria-hidden="true" size={23}/><div><h3>{name}</h3><p>{detail}</p></div></li>;
    })}</ul></div></section>
    <section className={s.sageSection}><div className={s.wrap}><div className={s.intro}><h2>Easy for customers. Fair for you.</h2></div><ul className={s.principles}>{principles.map(([name, detail]) => <li key={name}><Check aria-hidden="true" size={19}/><h3>{name}</h3><p>{detail}</p></li>)}</ul></div></section>
    <section id="pricing" className={s.section}><div className={s.rateCard}>
      <div><h2>One simple plan.</h2><p className={s.price}>₹{monthlyInr.toLocaleString("en-IN")}<small> / month</small></p><p>Your first {trialDays} days are free. No card needed.</p><div className={s.actions}><TrialLink/><Link className={s.textLink} href="/pricing">Explore pricing <ArrowRight size={16}/></Link></div></div>
      <div className={s.included}><h3>What’s included</h3><ul>{included.map(item => <li key={item}><Check size={17}/>{item}</li>)}</ul></div>
    </div></section>
    <section className={s.sageSection}><div className={s.editorial}><h2>Questions before you join?</h2><div className={s.faq}>{faqs.map(([question, answer]) => <details key={question}><summary>{question}<ChevronDown aria-hidden="true" size={19}/></summary><p>{answer}</p></details>)}</div></div></section>
    <section id="early-access" className={s.finalBand}><div className={s.wrap}><h2>Open your WhatsApp store.</h2><p>Open your store with your first service, your hours and your prices. Customers can start wherever they find you.</p><TrialLink/></div></section>
  </main></div><SiteFooter tagline={homeHeadline}/></>;
}
