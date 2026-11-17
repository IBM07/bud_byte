import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Approvals" };

export default function Page() {
  return <PageHeader title="Approvals" description="This screen is being built in Phase 5." />;
}
