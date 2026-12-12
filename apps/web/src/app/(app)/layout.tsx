import "@/lib/app-fonts";

import { Suspense, ViewTransition } from "react";

import { ApprovalsBadge } from "@/components/shell/badges";
import { PreviewBadge } from "@/components/shell/preview-badge";
import { SessionGuard } from "@/components/shell/session-guard";
import { BottomNav, MobileHeader, SideNav } from "@/components/shell/app-nav";
import { ThemeToggle } from "@/components/theme-toggle";

export default function AppLayout({ children }: LayoutProps<"/">) {
  const badge = (
    <Suspense fallback={null}>
      <ApprovalsBadge />
    </Suspense>
  );
  const preview = <PreviewBadge />;

  return (
    <div className="flex min-h-dvh flex-1">
      <a
        href="#main"
        className="sr-only focus-visible:not-sr-only focus-visible:fixed focus-visible:left-4 focus-visible:top-4 focus-visible:z-50 focus-visible:rounded-md focus-visible:bg-primary focus-visible:px-4 focus-visible:py-2 focus-visible:font-medium focus-visible:text-on-primary"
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
            <div className="mx-auto w-full max-w-3xl has-[[data-wide]]:max-w-6xl">{children}</div>
          </ViewTransition>
        </main>
      </div>

      <BottomNav approvalsBadge={badge} />
      <Suspense fallback={null}>
        <SessionGuard />
      </Suspense>
    </div>
  );
}
