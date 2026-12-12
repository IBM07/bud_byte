import type { Metadata } from "next";

import { Closer, Footer } from "@/components/landing/closer";
import { Faq } from "@/components/landing/faq";
import { HowItWorks } from "@/components/landing/how-it-works";
import { LandingNav } from "@/components/landing/landing-nav";
import { SmoothScroll } from "@/components/landing/smooth-scroll";
import { GEOMETRY, Story } from "@/components/landing/story/story";
import { cn } from "@/lib/cn";
import { Trust } from "@/components/landing/trust";

export const metadata: Metadata = {
  title: { absolute: "BudByte: the buddy that remembers for you" },
  description:
    "Tell BudByte something once. It remembers, nudges you kindly when it's time, and helps get it done, even from your phone. Free and open source.",
};

// Landing page: "The Day Alex Forgot", then the conventional sections. Spec:
// .scratch/landing-3d-story/spec.md; surface brief: design-system/budbyte/pages/landing.md.
export default function Home() {
  return (
    <>
      <SmoothScroll />
      <LandingNav />
      <main id="main" className={cn("flex-1 overflow-x-clip", GEOMETRY)}>
        <Story />
        {/* Stations: the 3D world stays behind every section; each holds one floating card. */}
        <Trust />
        <HowItWorks />
        <Faq />
        <Closer />
      </main>
      <div className="relative z-10">
        <Footer />
      </div>
    </>
  );
}
