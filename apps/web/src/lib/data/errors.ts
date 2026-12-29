/** What the user reads when saving something fails. Pure, so it is unit tested. */
export type Subject = "memory" | "profile" | "proposal" | "todo" | "nudges";

const GENERIC = "Something went wrong on our side. Try again in a moment.";

export function memoryError(subject: Subject, status: number, code: string | null): string {
  if (status === 429) return "Too many changes at once. Wait a minute and try again.";
  if (status === 409) {
    if (code === "stale_proposal") return "Your profile changed since BudByte suggested it. Reload to see the latest.";
    if (code === "duplicate" && subject === "todo") return "You already have that to-do for then.";
    if (code === "duplicate") return "You already have a memory that says that.";
    if (code === "busy") return "BudByte is still answering you. Try again in a moment.";
    if (code === "version_conflict") return "Your profile changed somewhere else. Reload to see the latest.";
    return GENERIC;
  }
  if (status === 404) {
    if (subject === "proposal") return "That suggestion was already handled. Reload to see the latest.";
    if (subject === "todo") return "That to-do is already gone.";
    return "That memory is already gone. Reload to see the latest.";
  }
  if (status === 422) {
    if (subject === "todo") return "BudByte couldn't use that title or date. Check them and try again.";
    if (subject === "nudges") return "One of those times isn't valid. Check them and save again.";
    return subject === "profile"
      ? "That's over 4000 characters. Trim it a little and save again."
      : "A memory can be up to 300 characters. Shorten it and try again.";
  }
  return GENERIC;
}
