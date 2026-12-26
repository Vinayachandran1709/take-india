"use client";

import Image from "next/image";
import { useState } from "react";
import { publicImage } from "@/lib/merchant-page";
import type { Photo } from "@/lib/types";

export function ServicePhotos({ title, photos }: { title: string; photos: Photo[] }) {
  const [active, setActive] = useState(0);
  const available = photos.filter(photo => publicImage(photo.url));
  const index = Math.min(active, available.length - 1);
  const photo = available[index];
  if (!photo) return null;
  const main = publicImage(photo.url);
  if (!main) return null;
  return <div className="mt-5 min-w-0">
    <Image src={main} alt={title + ", photo " + (index + 1)} width={photo.width} height={photo.height}
      unoptimized className="h-auto w-full rounded-2xl" />
    {available.length > 1 && <div className="mt-3 flex max-w-full gap-2 overflow-x-auto">
      {available.map((item, position) => {
        const thumb = publicImage(item.thumb_url) || publicImage(item.url);
        return thumb && <button type="button" key={item.id} aria-pressed={index === position}
          onClick={() => setActive(position)} aria-label={"Show photo " + (position + 1)}
          className="min-h-11 shrink-0 rounded-xl border p-1">
          <Image src={thumb} alt={title + ", photo " + (position + 1)} width={80} height={64}
            unoptimized className="aspect-[4/3] w-20 rounded-lg object-cover" />
        </button>;
      })}
    </div>}
  </div>;
}
