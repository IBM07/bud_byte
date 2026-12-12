import type { Metadata } from "next";
import { Suspense } from "react";

import { SessionNotice } from "./session-notice";
import { SignInForm } from "./sign-in-form";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <div className="w-full max-w-md">
      <h1 className="text-[2.25rem] font-bold sm:text-[2.75rem]">
        Pick up where you <span className="highlight highlight-animate">left off</span>
      </h1>
      <p className="mt-3 text-fg-muted">Sign in to your buddy. New here? Signing in creates your account.</p>
      <Suspense fallback={null}>
        <SessionNotice />
      </Suspense>
      <SignInForm />
    </div>
  );
}
