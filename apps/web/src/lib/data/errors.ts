/** What the user reads when a memory, profile or proposal request fails. Pure, so it is unit tested. */
export type Subject = "memory" | "profile" | "proposal";

const GENERIC = "Something went wrong on our side. Try again in a moment.";

export function memoryError(subject: Subject, status: number, code: string | null): string {
  if (status === 429) return "Too many changes at once. Wait a minute and try again.";
  if (status === 409) {
    if (code === "stale_proposal") return "Your profile changed since BudByte suggested it. Reload to see the latest.";
    if (code === "duplicate") return "You already have a memory that says that.";
    if (code === "version_conflict") return "Your profile changed somewhere else. Reload to see the latest.";
    return GENERIC;
  }
  if (status === 404) {
    if (subject === "proposal") return "That suggestion was already handled. Reload to see the latest.";
    return "That memory is already gone. Reload to see the latest.";
  }
  if (status === 422) {
    return subject === "profile"
      ? "That's over 4000 characters. Trim it a little and save again."
      : "A memory can be up to 300 characters. Shorten it and try again.";
  }
  return GENERIC;
}
