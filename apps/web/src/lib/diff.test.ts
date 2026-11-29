import { describe, expect, it } from "vitest";

import { diffLines, diffStats } from "./diff";

describe("diffLines", () => {
  it("marks unchanged text as same", () => {
    expect(diffLines("a\nb", "a\nb")).toEqual([
      { type: "same", text: "a" },
      { type: "same", text: "b" },
    ]);
  });

  it("treats empty text as no lines", () => {
    expect(diffLines("", "")).toEqual([]);
    expect(diffLines("", "new")).toEqual([{ type: "added", text: "new" }]);
    expect(diffLines("old", "")).toEqual([{ type: "removed", text: "old" }]);
  });

  it("shows an edited line as removed then added, keeping its neighbours", () => {
    expect(diffLines("name: Sam\nlikes: tea\ncity: Pune", "name: Sam\nlikes: coffee\ncity: Pune")).toEqual([
      { type: "same", text: "name: Sam" },
      { type: "removed", text: "likes: tea" },
      { type: "added", text: "likes: coffee" },
      { type: "same", text: "city: Pune" },
    ]);
  });

  it("keeps the longest common run when lines move", () => {
    const out = diffLines("a\nb\nc\nd", "b\nc\nd\na");
    expect(out.filter((l) => l.type === "same").map((l) => l.text)).toEqual(["b", "c", "d"]);
    expect(diffStats(out)).toEqual({ added: 1, removed: 1 });
  });

  it("rebuilds both sides exactly", () => {
    const before = "x\ny\nz\ny";
    const after = "y\nq\nz\nx";
    const out = diffLines(before, after);
    expect(out.filter((l) => l.type !== "added").map((l) => l.text).join("\n")).toBe(before);
    expect(out.filter((l) => l.type !== "removed").map((l) => l.text).join("\n")).toBe(after);
  });
});

describe("diffStats", () => {
  it("counts added and removed lines", () => {
    expect(
      diffStats([
        { type: "added", text: "a" },
        { type: "added", text: "b" },
        { type: "removed", text: "c" },
        { type: "same", text: "d" },
      ]),
    ).toEqual({ added: 2, removed: 1 });
  });
});
