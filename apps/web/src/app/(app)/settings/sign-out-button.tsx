"use client";

import { Loader2, LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { actions } from "@/lib/data/actions";

export function SignOutButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  const signOut = async () => {
    setBusy(true);
    const res = await actions.logout();
    if (!res.ok) {
      setBusy(false);
      toast({ title: "Couldn't sign out", description: "Check your connection and try again.", tone: "danger" });
      return;
    }
    router.replace("/sign-in");
  };

  return (
    <Button variant="secondary" size="sm" disabled={busy} onClick={() => void signOut()}>
      {busy ? <Loader2 className="animate-spin motion-reduce:animate-none" aria-hidden="true" /> : <LogOut aria-hidden="true" />}
      Sign out
    </Button>
  );
}
