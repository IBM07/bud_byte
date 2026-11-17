Status: done
Type: feature
Blocked by: 01
Acceptance: tokens wired into Tailwind v4 @theme; fonts via next/font; theme toggle (light/dark/system) works without flash; Motion installed; reduced-motion respected; build green

# UI foundation

Install Motion, Radix primitives (via shadcn), lucide icons, clsx/tailwind-merge. CSS variables from tokens, motion token module, cn() helper.

## Comments
- 2026-11-17 done: tokens in apps/web/src/styles/tokens.css mapped via Tailwind v4 @theme; motion tokens src/lib/motion.ts; next-themes (light/system/dark, no flash); MotionConfig reducedMotion=user; Button, Chip, Card, Skeleton, Highlight, ThemeToggle. Deps: motion, radix-ui, lucide-react, cva, clsx, tailwind-merge, next-themes.
