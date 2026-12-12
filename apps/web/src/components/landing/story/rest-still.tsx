/**
 * Reduced motion: the fixed 3D stage is off, so each chapter and station shows its rendered
 * still (public/story/*.webp, scripts/render-stills.mjs) above its card; on short landscape
 * screens (`side:`) beside the card column instead, pinned while the card scrolls. Static:
 * no crossfade, no scripting. Invisible otherwise (display:none, so nothing is fetched;
 * every image is native-lazy and the hero's is in view on load).
 * Light and dark variants swap with the theme class.
 */
export function RestStill({ name, of = "station" }: { name: string; of?: "station" | "chapter" }) {
  // A station is only the card column wide (the still sits just past its right edge); a
  // chapter section is full width (the still starts where the column ends).
  const place =
    of === "chapter"
      ? "side:motion-reduce:left-(--col) side:motion-reduce:right-0"
      : "side:motion-reduce:left-full side:motion-reduce:w-[calc(100vw-var(--col))]";
  const img = "size-full rounded-[1.1rem] object-cover object-center shadow-md";
  return (
    <div
      aria-hidden="true"
      data-rest-still={name}
      className={`hidden motion-reduce:order-first motion-reduce:block side:motion-reduce:absolute side:motion-reduce:inset-y-0 ${place}`}
    >
      <div className="mx-auto mb-2 h-[min(56svh,36rem)] w-full max-w-[56rem] side:sticky side:top-0 side:mb-0 side:h-svh side:max-w-none side:pb-6 side:pr-6 side:pt-16">
        {/* eslint-disable @next/next/no-img-element */}
        <img src={`/story/${name}.webp`} alt="" loading="lazy" decoding="async" className={`${img} dark:hidden`} />
        <img src={`/story/${name}-dark.webp`} alt="" loading="lazy" decoding="async" className={`${img} hidden dark:block`} />
        {/* eslint-enable @next/next/no-img-element */}
      </div>
    </div>
  );
}
