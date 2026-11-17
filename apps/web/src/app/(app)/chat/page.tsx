import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Chat" };

export default function Page() {
  return <PageHeader title="Chat" description="This screen is being built in Phase 5." />;
}
