/**
 * POST /chat/messages and read the text/event-stream with fetch + ReadableStream
 * (EventSource can't POST). Events: token {text}, done {message_id, tier, chips, actions}, error {code, message}.
 */
// TODO(gen): replace with @budbyte/api-client types once the client is regenerated.
import { fetchHistory } from "@/lib/chat-refresh";
import { type ApiAction, mapAction } from "@/lib/data/map";
import type { ChatAction, ChatChip, ChatMessage, LlmTier } from "@/lib/data/types";

export type ChatErrorCode = "busy" | "quota" | "providers_down" | "internal" | "unauthorized" | "network";

export interface ChatDone {
  messageId: string;
  tier: LlmTier;
  chips: ChatChip[];
  actions: ChatAction[];
}

export interface ChatHandlers {
  onToken: (text: string) => void;
  onDone: (done: ChatDone) => void;
  onError: (code: ChatErrorCode, message: string) => void;
}

/** What the user reads when a chat error comes back. The server's own message is not shown raw. */
export const CHAT_ERROR_COPY: Record<ChatErrorCode, string> = {
  busy: "BudByte is still answering your last message. Give it a moment, then send this again.",
  quota: "You've used today's allowance. It resets at midnight UTC, or add your own key in Settings to keep going.",
  providers_down: "The AI providers are all busy right now. Your message wasn't lost. Try again in a minute.",
  internal: "Something went wrong on our side. Try again in a moment.",
  unauthorized: "Your session ended. Sign in again to keep chatting.",
  network: "Couldn't reach BudByte. Check your connection and try again.",
};

const isCode = (c: unknown): c is ChatErrorCode =>
  c === "busy" || c === "quota" || c === "providers_down" || c === "internal";

function parseBlock(block: string): { event: string; data: string } | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith(":")) continue; // comment / keep-alive
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  return data.length ? { event, data: data.join("\n") } : null;
}

export async function streamChat(text: string, handlers: ChatHandlers, signal: AbortSignal): Promise<void> {
  let finished = false;
  const done = (d: ChatDone) => {
    finished = true;
    handlers.onDone(d);
  };
  const fail = (code: ChatErrorCode, message = "") => {
    finished = true;
    handlers.onError(code, message);
  };

  let res: Response;
  try {
    res = await fetch("/api/chat/messages", {
      method: "POST",
      headers: { "content-type": "application/json", accept: "text/event-stream" },
      body: JSON.stringify({ text }),
      signal,
    });
  } catch (err) {
    if (signal.aborted) return;
    fail("network", err instanceof Error ? err.message : "");
    return;
  }

  if (res.status === 401) return fail("unauthorized");
  if (!res.ok || !res.body) return fail(res.status === 429 ? "quota" : "internal");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { value, done: eof } = await reader.read();
      buffer += decoder.decode(value, { stream: !eof }).replace(/\r\n/g, "\n");
      let sep: number;
      while ((sep = buffer.indexOf("\n\n")) !== -1) {
        const msg = parseBlock(buffer.slice(0, sep));
        buffer = buffer.slice(sep + 2);
        if (!msg) continue;
        let payload: Record<string, unknown>;
        try {
          payload = JSON.parse(msg.data) as Record<string, unknown>;
        } catch {
          continue;
        }
        if (msg.event === "token" && typeof payload.text === "string") {
          handlers.onToken(payload.text);
        } else if (msg.event === "done") {
          done({
            messageId: String(payload.message_id ?? ""),
            tier: (payload.tier as LlmTier) ?? "full",
            chips: Array.isArray(payload.chips) ? (payload.chips as ChatChip[]).filter((c) => typeof c === "object" && c !== null) : [],
            actions: Array.isArray(payload.actions) ? (payload.actions as ApiAction[]).map(mapAction) : [],
          });
        } else if (msg.event === "error") {
          fail(isCode(payload.code) ? payload.code : "internal", String(payload.message ?? ""));
        }
      }
      if (eof) break;
    }
  } catch (err) {
    if (signal.aborted) return;
    if (!finished) fail("network", err instanceof Error ? err.message : "");
    return;
  }
  // The stream ended without a done or error event: treat as a dropped connection.
  if (!finished && !signal.aborted) fail("network");
}

/**
 * After a send failed before the reply started: the conversation, if the server did save `text`
 * (so sending it again would duplicate it). "New" means its newest user message has that text and
 * an id this page hasn't shown yet (`shown`); ids, not times, because the clocks can differ.
 * Null if it didn't save it, or if the server can't be reached.
 */
export async function findDelivered(text: string, shown: ReadonlySet<string>): Promise<ChatMessage[] | "unauthorized" | null> {
  const history = await fetchHistory();
  if (!history || history === "unauthorized") return history;
  const { messages } = history;
  const last = messages.findLast((m) => m.role === "user");
  return last && last.text === text && !shown.has(last.id) ? messages : null;
}
