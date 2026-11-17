import { Activity, Inbox, ListChecks, MessageCircle, Settings, Sparkles, Sun } from "lucide-react";

export const NAV_ITEMS = [
  { href: "/today", label: "Today", Icon: Sun, mobile: true },
  { href: "/chat", label: "Chat", Icon: MessageCircle, mobile: true },
  { href: "/todos", label: "To-dos", Icon: ListChecks, mobile: true },
  { href: "/memory", label: "Memory", Icon: Sparkles, mobile: true },
  { href: "/approvals", label: "Approvals", Icon: Inbox, mobile: false },
  { href: "/activity", label: "Activity", Icon: Activity, mobile: false },
  { href: "/settings", label: "Settings", Icon: Settings, mobile: false },
] as const;

export type NavHref = (typeof NAV_ITEMS)[number]["href"];
