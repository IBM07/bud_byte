import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/page-header";

export const metadata: Metadata = { title: "Today" };

export default function Page() {
  return <PageHeader title="Today" description="This screen is being built in Phase 5." />;
}
