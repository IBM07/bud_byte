import { Bricolage_Grotesque, JetBrains_Mono } from "next/font/google";

/*
 * App-route preload. The root layout declares the display and mono faces with preload:false so
 * the landing page can hold them back until after load (globals.css .fonts-ready). These
 * twins have the same options except preload, so they resolve to the same font files; being
 * imported by the (app) and (auth) layouts only, they make those routes preload the files and
 * render headings in Bricolage on first paint. The landing never imports this module.
 */
export const appBricolage = Bricolage_Grotesque({
  subsets: ["latin"],
  axes: ["opsz", "wdth"],
  display: "swap",
});

export const appJetbrains = JetBrains_Mono({
  subsets: ["latin"],
  display: "swap",
});
