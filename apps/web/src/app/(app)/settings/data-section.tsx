import { Download, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";

import { SettingsSection } from "./section";

/** Neither export nor account deletion exists yet, so nothing here can be pressed. */
export function DataSection() {
  return (
    <SettingsSection
      id="data"
      title="Your data"
      description="BudByte stores what you tell it so it can remember for you. Free AI providers may use messages to improve their models."
    >
      <Card className="flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="font-semibold">Download everything</p>
            <p className="text-[0.9375rem] text-fg-muted">Memories, to-dos, chats, your profile and the activity log, as a zip file.</p>
            <NotReady id="export-later" />
          </div>
          <Button variant="secondary" disabled aria-describedby="export-later">
            <Download aria-hidden="true" />
            Export my data
          </Button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-6">
          <div className="min-w-0">
            <p className="font-semibold">Delete your account</p>
            <p className="text-[0.9375rem] text-fg-muted">Erases everything for good.</p>
            <NotReady id="delete-later" />
          </div>
          <Button variant="secondary" disabled aria-describedby="delete-later">
            <Trash2 aria-hidden="true" />
            Delete account
          </Button>
        </div>
      </Card>
    </SettingsSection>
  );
}

function NotReady({ id }: { id: string }) {
  return (
    <p id={id} className="mt-1 text-[0.9375rem] font-medium">
      Not ready yet
    </p>
  );
}
