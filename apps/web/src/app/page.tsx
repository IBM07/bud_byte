import type { Metadata } from "next";

import { Closer, Footer } from "@/components/landing/closer";
import { DayStory } from "@/components/landing/day-story";
import { Hero } from "@/components/landing/hero";
import { SmoothScroll } from "@/components/landing/smooth-scroll";
import { Trust } from "@/components/landing/trust";

export const metadata: Metadata = {
  title: { absolute: "BudByte: the buddy that remembers for you" },
  description:
    "Tell BudByte something once. It remembers, nudges you kindly when it's time, and helps get it done, even from your phone. Free and open source.",
};

// Landing page. Design brief + direction contract: design-system/budbyte/pages/landing.md.
export default function Home() {
  return (
    <>
      <SmoothScroll />
      <main id="main" className="flex-1 overflow-x-clip">
        <Hero />
        <DayStory />
        <Trust />
        <Closer />
      </main>
      <Footer />
    </>
  );
}
