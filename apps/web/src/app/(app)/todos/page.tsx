import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "To-dos" };

export default function Page() {
  return <PageHeader title="To-dos" description="This screen is being built in Phase 5." />;
}
