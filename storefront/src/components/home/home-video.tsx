"use client";

import Image from "next/image";
import { Play } from "lucide-react";
import { useState } from "react";
import { film } from "./home-content";
import s from "./home.module.css";

export function HomeVideo() {
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  return <figure className={s.cinema} id="product-film">
    <div className={s.player}>
      {playing ? <video
        ref={element => element?.focus()}
        tabIndex={0} aria-label="typein product film" width={film.width} height={film.height}
        controls autoPlay playsInline preload="none" src={film.src} poster={film.poster}
        onError={() => setFailed(true)}
      /> : <button type="button" className={s.play} aria-label="Play the typein film, 1 minute 18 seconds" onClick={() => setPlaying(true)}>
        <Image src={film.poster} width={film.width} height={film.height} loading="lazy" unoptimized alt="" />
        <span className={s.playKey}><Play size={20} fill="currentColor" /> Play film <small>{film.duration}</small></span>
      </button>}
    </div>
    {failed && <a className={s.filmFallback} href={film.src}>Open the video file</a>}
    <figcaption>Original typein concept film. The food ordering and review features shown are outside the current release.</figcaption>
  </figure>;
}
