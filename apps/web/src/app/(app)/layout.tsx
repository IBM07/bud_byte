import { Suspense, ViewTransition } from "react";

import { ApprovalsBadge, PreviewBadge } from "@/components/shell/badges";
import { BottomNav, MobileHeader, SideNav } from "@/components/shell/app-nav";
import { ThemeToggle } from "@/components/theme-toggle";
import { PREVIEW_MODE } from "@/lib/data";

export default function AppLayout({ children }: LayoutProps<"/">) {
  const badge = (
    <Suspense fallback={null}>
      <ApprovalsBadge />
    </Suspense>
  );
  const preview = PREVIEW_MODE ? <PreviewBadge /> : null;

  return (
    <div className="flex min-h-dvh flex-1">
      <a
        href="#main"
        className="fixed left-4 top-4 z-50 -translate-y-20 rounded-md bg-primary px-4 py-2 font-medium text-on-primary focus-visible:translate-y-0"
      >
        Skip to content
      </a>

      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 border-r border-border md:block">
        <SideNav
          approvalsBadge={badge}
          footer={
            <>
              {preview}
              <ThemeToggle className="self-start" />
            </>
          }
        />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <MobileHeader badge={preview} />
        <main id="main" tabIndex={-1} className="flex-1 px-4 pb-28 pt-6 outline-none sm:px-8 md:pb-12 md:pt-10 lg:px-12">
          <ViewTransition default="page">
            <div className="mx-auto w-full max-w-3xl">{children}</div>
          </ViewTransition>
        </main>
      </div>

      <BottomNav approvalsBadge={badge} />
    </div>
  );
}
