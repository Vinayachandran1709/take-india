/** The button of a WhatsApp message. A template can hold only one fixed address, so this opens the right page. */
const TARGETS: [RegExp, string][] = [
  [/^b-([A-Za-z0-9_-]{43})$/, "/manage/"],
  [/^p-([A-Za-z0-9_-]{43})$/, "/plan/"],
  [/^s-([a-z0-9]+(?:-[a-z0-9]+)*)$/, "/"],
];

export async function GET(_request: Request, { params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  const found = TARGETS.map(([pattern, path]) => [pattern.exec(code)?.[1], path]).find(([value]) => value);
  return new Response(null, { status: 307, headers: {
    Location: found ? `${found[1]}${found[0]}` : "/",
    "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow",
  } });
}
