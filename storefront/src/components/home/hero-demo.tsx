"use client";

import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Pause, Play } from "lucide-react";
import { journey } from "./home-content";
import s from "./home.module.css";

export function HeroDemo({ screens, studioCard, agenda }: { screens: ReactNode[]; studioCard: ReactNode; agenda: ReactNode }) {
  const [step, setStep] = useState(0);
  const [paused, setPaused] = useState(false);
  const [hover, setHover] = useState(false);
  const [focus, setFocus] = useState(false);
  const [reduce, setReduce] = useState(true);
  const [hidden, setHidden] = useState(false);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  useEffect(() => {
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => { setReduce(motion.matches); setHidden(document.hidden); };
    sync();
    motion.addEventListener("change", sync);
    document.addEventListener("visibilitychange", sync);
    return () => { motion.removeEventListener("change", sync); document.removeEventListener("visibilitychange", sync); };
  }, []);
  const running = !(paused || hover || focus || reduce || hidden);
  useEffect(() => {
    if (!running) return;
    const timer = window.setTimeout(() => setStep((step + 1) % journey.length), 3500);
    return () => window.clearTimeout(timer);
  }, [running, step]);
  useEffect(() => {
    const tab = tabs.current[step];
    const list = tab?.parentElement;
    if (tab && list && list.scrollWidth > list.clientWidth) {
      list.scrollLeft = tab.offsetLeft - (list.clientWidth - tab.offsetWidth) / 2;
    }
  }, [step]);
  function navigate(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let target = index;
    if (event.key === "ArrowRight") target = (index + 1) % journey.length;
    else if (event.key === "ArrowLeft") target = (index + journey.length - 1) % journey.length;
    else if (event.key === "Home") target = 0;
    else if (event.key === "End") target = journey.length - 1;
    else return;
    event.preventDefault();
    setStep(target);
    tabs.current[target]?.focus();
  }
  return <figure className={s.demo}
    onPointerEnter={event => { if (event.pointerType === "mouse") setHover(true); }}
    onPointerLeave={() => setHover(false)} onFocusCapture={() => setFocus(true)}
    onBlurCapture={event => { if (!event.currentTarget.contains(event.relatedTarget)) setFocus(false); }}>
    <div className={s.stage} data-booked={step >= 4}>
      {studioCard}
      <div className={s.phone}>
        <div className={s.phoneChrome} aria-hidden="true"><b>9:41</b><span className={s.notch}/><span>▮▮ ▰</span></div>
        {journey.map(([label, description], index) => <div key={label} id={`booking-panel-${index}`} role="tabpanel"
          aria-labelledby={`booking-tab-${index}`} hidden={step !== index} className={s.screen}>
          <span className={s.sr}>{description}</span><div aria-hidden="true">{screens[index]}</div>
        </div>)}
        <span className={s.homeBar} aria-hidden="true" />
      </div>
      {agenda}
    </div>
    <div className={s.demoControls}>
      <div role="tablist" aria-label="Example booking steps" className={s.tabs}>
        {journey.map(([label], index) => <button type="button" key={label} id={`booking-tab-${index}`} role="tab"
          aria-controls={`booking-panel-${index}`} aria-selected={step === index} tabIndex={step === index ? 0 : -1}
          ref={el => { tabs.current[index] = el; }} onClick={() => setStep(index)} onKeyDown={event => navigate(event, index)}>
          {label}{step === index && <span key={String(running)} className={running ? s.progress : s.still} />}
        </button>)}
      </div>
      {!reduce && <button className={s.motion} aria-label={paused ? "Resume booking demo" : "Pause booking demo"}
        type="button" onClick={() => setPaused(!paused)}>{paused ? <Play size={16}/> : <Pause size={16}/>}</button>}
    </div>
    <figcaption>Example storefront for Meera Salon, a fictional business.</figcaption>
  </figure>;
}
