import assert from "node:assert/strict";
import { test } from "node:test";

import { telegramAppLink } from "./telegram-login.ts";

test("the app link carries the bot and the sign-in code, from either address", () => {
  const app = "tg://resolve?domain=BudByteBot&start=login_aB-9_x";
  assert.equal(telegramAppLink("https://telegram.me/BudByteBot?start=login_aB-9_x"), app);
  assert.equal(telegramAppLink("https://t.me/BudByteBot?start=login_aB-9_x"), app);
  assert.equal(telegramAppLink("https://telegram.me/BudByteBot"), "tg://resolve?domain=BudByteBot");
});

test("anything that isn't a Telegram bot link gives no app link", () => {
  for (const link of ["https://evil.example/BudByteBot?start=x", "https://telegram.me/a?start=x&y=1", "javascript:alert(1)"]) {
    assert.equal(telegramAppLink(link), null);
  }
});
