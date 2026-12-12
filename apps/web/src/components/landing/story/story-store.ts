"use client";

import { useSyncExternalStore } from "react";

import { chapterAt } from "./chapters";

/*
 * Story progress p (0..1), written by the scroll timeline, read by the stage (imperatively,
 * every frame, no React renders), the chapter rail and the debug HUD (React, on change).
 */

type Listener = (p: number) => void;

let progress = 0;
const listeners = new Set<Listener>();

export function setProgress(p: number) {
  const next = Math.min(1, Math.max(0, p));
  if (next === progress) return;
  progress = next;
  listeners.forEach((l) => l(progress));
}

export const getProgress = () => progress;

/** Imperative subscription (called immediately with the current value). */
export function subscribeProgress(l: Listener) {
  listeners.add(l);
  l(progress);
  return () => {
    listeners.delete(l);
  };
}

const subscribe = (onChange: () => void) => {
  listeners.add(onChange);
  return () => {
    listeners.delete(onChange);
  };
};

/** Active chapter number; re-renders only when the chapter changes. */
export function useChapterN() {
  return useSyncExternalStore(
    subscribe,
    () => chapterAt(progress).n,
    () => 1,
  );
}

/** Raw progress for the debug HUD (re-renders every change; debug only). */
export function useProgress() {
  return useSyncExternalStore(
    subscribe,
    () => progress,
    () => 0,
  );
}

/*
 * Page progress q (0..1) over the stations after the story (trust ... closer), the
 * epilogue's second scroll axis. Same shape as p: written by use-story-progress.
 */
let page = 0;
const pageListeners = new Set<Listener>();

export function setPage(q: number) {
  const next = Math.min(1, Math.max(0, q));
  if (next === page) return;
  page = next;
  pageListeners.forEach((l) => l(page));
}

export const getPage = () => page;

/** Imperative subscription (called immediately with the current value). */
export function subscribePage(l: Listener) {
  pageListeners.add(l);
  l(page);
  return () => {
    pageListeners.delete(l);
  };
}

const subscribeQ = (onChange: () => void) => {
  pageListeners.add(onChange);
  return () => {
    pageListeners.delete(onChange);
  };
};

/** True while the epilogue plays (q > 0); re-renders only when that flips. */
export function useInEpilogue() {
  return useSyncExternalStore(
    subscribeQ,
    () => page > 0,
    () => false,
  );
}

/*
 * Idle motion (breathing, blinks, drifting thoughts) runs on its own clock, so it needs a
 * pause control (WCAG 2.2.2). `live` is true once the 3D world draws; the button shows
 * only then. Scrolling still moves the story while paused: that motion is the reader's.
 */
type Motion = { paused: boolean; live: boolean };
let motion: Motion = { paused: false, live: false };
const motionListeners = new Set<() => void>();
const setMotion = (next: Partial<Motion>) => {
  motion = { ...motion, ...next };
  motionListeners.forEach((l) => l());
};
export const setPaused = (paused: boolean) => setMotion({ paused });
export const setLive = (live: boolean) => setMotion({ live });
export const getMotion = () => motion;
export function subscribeMotion(l: () => void) {
  motionListeners.add(l);
  return () => {
    motionListeners.delete(l);
  };
}
const SERVER_MOTION: Motion = { paused: false, live: false };
export function useMotion() {
  return useSyncExternalStore(subscribeMotion, getMotion, () => SERVER_MOTION);
}

/*
 * Chapter 7's approval (owner rec #4: a real, clickable Approve). The visitor can approve
 * or decline in the chat card; scrolling past the ch7.approve label approves for them, so
 * the scripted story still reaches its payoff. The 3D monitor follows the same state.
 */
export type Approval = "pending" | "approved" | "declined";
let approval: Approval = "pending";
const approvalListeners = new Set<() => void>();
export const getApproval = () => approval;
export function setApproval(next: Approval) {
  if (next === approval) return;
  approval = next;
  approvalListeners.forEach((l) => l());
}
export function subscribeApproval(l: () => void) {
  approvalListeners.add(l);
  return () => {
    approvalListeners.delete(l);
  };
}
export function useApproval() {
  return useSyncExternalStore(subscribeApproval, getApproval, () => "pending" as Approval);
}

/* The scroll timeline failed to load: the story is stacked and nothing is scripted. */
let fallback = false;
const fallbackListeners = new Set<() => void>();
export function setFallback(next: boolean) {
  if (next === fallback) return;
  fallback = next;
  fallbackListeners.forEach((l) => l());
}
const subscribeFallback = (l: () => void) => {
  fallbackListeners.add(l);
  return () => {
    fallbackListeners.delete(l);
  };
};
export function useFallback() {
  return useSyncExternalStore(subscribeFallback, () => fallback, () => false);
}
