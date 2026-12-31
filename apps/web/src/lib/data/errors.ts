/** What the user reads when saving something fails. Pure, so it is unit tested. */
export type Subject = "memory" | "profile" | "proposal" | "todo" | "nudges" | "device" | "approval" | "pairing";

const GENERIC = "Something went wrong on our side. Try again in a moment.";

export function memoryError(subject: Subject, status: number, code: string | null): string {
  if (status === 429) return "Too many changes at once. Wait a minute and try again.";
  if (status === 403 && (subject === "device" || subject === "approval" || subject === "pairing")) {
    return "Controlling a PC isn't open for your account yet.";
  }
  if (status === 409) {
    if (subject === "pairing") return "That wasn't the number on your PC, or the code ran out. Get a new code there and type it here.";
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
    if (subject === "device") return "That PC isn't paired any more.";
    if (subject === "approval") return "That request is gone, so nothing ran.";
    if (subject === "pairing") return "That code doesn't match a PC. Codes work for 10 minutes, so check it or get a new one there.";
    return "That memory is already gone. Reload to see the latest.";
  }
  if (status === 422) {
    if (subject === "pairing") return "That isn't a pairing code. It has 8 letters and digits, like ABCD-EFGH.";
    if (subject === "todo") return "BudByte couldn't use that title or date. Check them and try again.";
    if (subject === "nudges") return "One of those times isn't valid. Check them and save again.";
    return subject === "profile"
      ? "That's over 4000 characters. Trim it a little and save again."
      : "A memory can be up to 300 characters. Shorten it and try again.";
  }
  return GENERIC;
}
