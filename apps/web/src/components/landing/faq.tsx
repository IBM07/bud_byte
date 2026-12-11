import { ChevronDown } from "lucide-react";

import { cn } from "@/lib/cn";

import { Station, stationScroll } from "./station";
import { card, tilt } from "./story/story";

/*
 * Plain answers, only from facts in PRODUCT.md (no promises the product can't keep).
 * Native <details>: keyboard and screen-reader friendly with zero JS.
 */
const FAQ = [
  {
    q: "Is BudByte free?",
    a: "Yes. It's free and needs no credit card. It runs on free hosting tiers, and the code is open source under the MIT licence.",
  },
  {
    q: "What happens to what I tell it?",
    a: "It's stored on BudByte's servers so it can remember and follow up for you. You can export or delete it any time in Settings.",
  },
  {
    q: "Do I have to be at my computer?",
    a: "No. You can do everything from Telegram on your phone: tell it things, get nudges, and approve or turn down actions.",
  },
  {
    q: "Can it take over my computer?",
    a: "No. It can only do a small set of browser, file and system actions, each with a risk level. Risky ones wait for your OK, and deleting, sending or paying are turned off in this version.",
  },
  {
    q: "Which computers does it work on?",
    a: "The web app works in any modern browser. The helper that acts on your PC is being built for Windows first.",
  },
  {
    q: "Can I use it today?",
    a: "BudByte hasn't launched yet. The preview lets you explore every screen with sample data, so you can see how it works.",
  },
];

export function Faq() {
  return (
    <Station id="faq" aria-labelledby="faq-title">
      <div data-paper="" data-tall="" className={cn(card, stationScroll)} style={tilt(7)}>
        <h2 id="faq-title" className="station-rise text-[clamp(1.25rem,2.8svh+0.375rem,2.25rem)] font-bold leading-[1.05]">
          Questions, answered
        </h2>
        <div className="mt-1.5 md:mt-3 md:grid md:grid-cols-2 md:items-start md:gap-x-8 side:block">
          {FAQ.map((f) => (
            <details key={f.q} className="group border-t border-paper-ink/20">
              <summary className="flex min-h-9 cursor-pointer list-none items-center justify-between gap-3 rounded-sm py-1 text-[0.875rem] font-medium leading-snug transition-colors hover:text-primary md:min-h-11 md:text-[1rem] [&::-webkit-details-marker]:hidden">
                {f.q}
                <ChevronDown
                  className="size-5 shrink-0 text-paper-muted transition-transform duration-200 ease-out group-open:rotate-180 motion-reduce:transition-none"
                  aria-hidden="true"
                />
              </summary>
              <p className="pb-3 pr-8 text-[0.875rem] leading-normal text-paper-muted md:text-[0.9375rem]">{f.a}</p>
            </details>
          ))}
        </div>
      </div>
    </Station>
  );
}
