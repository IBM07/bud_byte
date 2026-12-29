/** Takes bold marks out of older buddy replies; new ones arrive without them (reply_guard.py). "2**3" stays. */
export function withoutBold(text: string): string {
  return text.replace(/(?<!\w)\*{2,3}|\*{2,3}(?!\w)/g, "");
}
