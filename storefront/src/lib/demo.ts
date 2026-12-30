import type { CSSProperties } from "react";

type DemoStore = {
  slug: string; name: string; line: string; tries: string; picture: string;
  brand: string; soft: string; ground: string;
};

// The names, services and prices live in backend/app/services/demo_catalogue.py.
export const DEMO_STORES: DemoStore[] = [
  { slug: "demo-salon", name: "Demo Salon", line: "Cuts, colour and care, with the stylist you like.",
    tries: "Choose a stylist, add extras, pay an advance", picture: "Two mirrors, a salon chair and bottles on a shelf",
    brand: "#8a4b45", soft: "#f8ebe6", ground: "#fdf8f5" },
  { slug: "demo-nails", name: "Demo Nail Studio", line: "Gel, extensions and nail art by appointment.",
    tries: "Gel and extensions with add-ons and an advance", picture: "A row of nail polish bottles and a fan of colour samples",
    brand: "#a13a5f", soft: "#fbe9ef", ground: "#fef8fa" },
  { slug: "demo-yoga", name: "Demo Yoga Studio", line: "Morning and evening classes for every level.",
    tries: "Free trial seats, a monthly plan, a 10-class plan", picture: "A yoga mat, blocks and plants by a sunny window",
    brand: "#3f7158", soft: "#e7f1ea", ground: "#fafbf5" },
  { slug: "demo-dance", name: "Demo Dance Studio", line: "Weekly batches for beginners, children and weekends.",
    tries: "Weekly batches, a trial class, a monthly plan", picture: "A dance studio with mirrors, a barre, a speaker and dance shoes",
    brand: "#5a4b99", soft: "#eeebf8", ground: "#faf9fd" },
  { slug: "demo-gym", name: "Demo Fitness Studio", line: "Memberships, group classes and personal training.",
    tries: "Memberships, a group class, a trainer", picture: "A rack of dumbbells, kettlebells and a bench",
    brand: "#36505e", soft: "#e6edf0", ground: "#f8fafb" },
  { slug: "demo-beauty-clinic", name: "Demo Skin Clinic", line: "Start with a consultation. Decide after that.",
    tries: "A consultation, private session names, a pack", picture: "A quiet consultation room with a table and two chairs",
    brand: "#4a638a", soft: "#e8edf5", ground: "#f9fafc" },
  { slug: "demo-wellness", name: "Demo Wellness Clinic", line: "First visits, follow-ups and online visits.",
    tries: "First visit, online visit, a 10-visit pack", picture: "A bright room with a chair and a laptop ready for an online visit",
    brand: "#3f6f6b", soft: "#e5f0ee", ground: "#f8fbfa" },
  { slug: "demo-bridal", name: "Demo Bridal Studio", line: "A calm trial before the big day.",
    tries: "A consultation, a trial with an advance", picture: "Makeup brushes, a lipstick, flowers and a mirror",
    brand: "#8e3b46", soft: "#f8e8e8", ground: "#fefaf6" },
  { slug: "demo-workshop", name: "Demo Dance Workshops", line: "Learn one full routine in one day.",
    tries: "One-day workshops, several seats, full payment", picture: "A small stage with coloured lights, speakers and a dance shoe",
    brand: "#574a8c", soft: "#eceaf6", ground: "#faf9fc" },
];

export const demoPicture = (slug: string) => `/demo/${slug}.svg`;
export const demoStore = (slug: string) => DEMO_STORES.find(store => store.slug === slug);

export function demoColours(slug: string): CSSProperties | undefined {
  const store = demoStore(slug);
  return store && {
    "--brand": store.brand, "--brand-soft": store.soft, "--background": store.ground,
    background: store.ground, minHeight: "100vh",
  } as CSSProperties;
}

export const DEMO_CUSTOMER = { name: "Demo Customer", phone: "+91 00000 00000" };
