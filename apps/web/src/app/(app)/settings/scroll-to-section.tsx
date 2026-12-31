"use client";

import { useEffect } from "react";

/**
 * Goes to the section named in the address (/settings#data). The sections stream in after the page
 * opens, so the browser and Next look for it too early and stay at the top. Render it after them.
 */
export function ScrollToSection() {
  useEffect(() => {
    const id = window.location.hash.slice(1);
    if (id) document.getElementById(id)?.scrollIntoView({ behavior: "instant" });
  }, []);
  return null;
}
