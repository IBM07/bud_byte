import type { Metadata } from "next";
import { Suspense } from "react";

import { Skeleton } from "@/components/ui/primitives";
import { getChat } from "@/lib/data";

import { ChatThread } from "./chat-thread";

export const metadata: Metadata = { title: "Chat" };

export default function ChatPage() {
  return (
    <div className="flex flex-col">
      <header className="mb-6">
        <h1 className="text-[2.25rem] font-bold sm:text-[3rem]">Chat</h1>
        <p className="mt-2 text-fg-muted">The same conversation you have on Telegram. Tell BudByte anything.</p>
      </header>
      <Suspense fallback={<ChatSkeleton />}>
        <ChatContent />
      </Suspense>
    </div>
  );
}

async function ChatContent() {
  const chat = await getChat();
  return <ChatThread initial={chat.messages} initialTier={chat.tier} timeZone={chat.timezone} now={chat.now} />;
}

function ChatSkeleton() {
  return (
    <div className="flex flex-col gap-5" aria-busy="true" aria-label="Loading conversation">
      <Skeleton className="ml-auto h-12 w-2/3 max-w-sm rounded-lg" />
      <Skeleton className="h-20 w-3/4 max-w-md rounded-lg" />
      <Skeleton className="ml-auto h-12 w-1/2 max-w-xs rounded-lg" />
      <Skeleton className="h-16 w-2/3 max-w-md rounded-lg" />
      <Skeleton className="mt-6 h-14 w-full rounded-lg" />
    </div>
  );
}
