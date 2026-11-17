import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Memory" };

export default function Page() {
  return <PageHeader title="Memory" description="This screen is being built in Phase 5." />;
}
