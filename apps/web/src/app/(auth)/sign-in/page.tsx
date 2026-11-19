import type { Metadata } from "next";

import { SignInForm } from "./sign-in-form";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <div className="w-full max-w-md">
      <h1 className="text-[2.25rem] font-bold sm:text-[2.75rem]">
        Pick up where you <span className="highlight highlight-animate">left off</span>
      </h1>
      <p className="mt-3 text-fg-muted">Sign in to your buddy. New here? The same buttons create your account.</p>
      <SignInForm />
    </div>
  );
}
