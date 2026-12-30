"use client";

import { useRef, useState } from "react";

import { useToast } from "@/components/ui/toast";
import { actions, type SavedTodo } from "@/lib/data/actions";
import type { Commitment } from "@/lib/data/types";
import { mergeFresh, trackSaves } from "@/lib/fresh-list";
import { useFresh } from "@/lib/use-fresh";

import type { TodoEdit } from "./todo-form";

/**
 * Optimistic to-do list: the UI updates instantly, the server call follows, and a failure puts
 * that one to-do back with an error toast. Changes to the same to-do are sent one after another,
 * and only the latest answer is shown, so quick taps can't cross.
 */
export function useTodos(initial: Commitment[]) {
  const [todos, setTodos] = useState(initial);
  const queue = useRef(new Map<string, Promise<SavedTodo>>());
  // The next occurrence that completing a repeating to-do created: reopening removes it again.
  const following = useRef(new Map<string, string>());
  // Removed here: a late answer to an earlier change must not bring one back.
  const removed = useRef(new Set<string>());
  const saves = useRef(trackSaves());
  const toast = useToast();

  useFresh(initial, (fresh) =>
    setTodos((shown) =>
      mergeFresh(fresh, shown, (id) => saves.current.has(id)).filter((t) => !removed.current.has(t.id)),
    ),
  );

  const put = (todo: Commitment) =>
    setTodos((list) => (list.some((t) => t.id === todo.id) ? list.map((t) => (t.id === todo.id ? todo : t)) : [...list, todo]));
  /** One the server just made: a list read a moment ago doesn't have it yet. */
  const putNew = (todo: Commitment) => {
    saves.current.end(todo.id);
    put(todo);
  };
  const drop = (id: string) => setTodos((list) => list.filter((t) => t.id !== id));

  /** Show `to` now and save it. `done` describes it, with an Undo back to `from`. */
  const save = async (from: Commitment, to: Commitment, done?: string): Promise<boolean> => {
    put(to);
    const before = queue.current.get(to.id) ?? Promise.resolve();
    const mine = before.then(() => actions.saveCommitment(to.id, from, to));
    queue.current.set(to.id, mine);
    saves.current.start(to.id);
    const res = await mine;
    saves.current.end(to.id);
    const latest = queue.current.get(to.id) === mine && !removed.current.has(to.id);
    if (!res.ok) {
      if (res.gone) drop(to.id);
      else if (latest) put(res.todo ?? from);
      if (removed.current.has(to.id)) return false;
      toast({ title: "Couldn't save that change", description: res.error, tone: "danger" });
      return false;
    }
    if (from.status === "done" && to.status !== "done") {
      const next = following.current.get(to.id);
      if (next) {
        drop(next);
        removed.current.add(next); // a list read before this may still have it
      }
      following.current.delete(to.id);
    }
    if (res.following) {
      following.current.set(to.id, res.following.id);
      putNew(res.following);
    }
    if (latest && res.todo) put(res.todo);
    if (done && !removed.current.has(to.id)) {
      toast({
        title: done,
        description: to.title,
        action: { label: "Undo", onClick: () => void save(res.todo ?? to, from) },
      });
    }
    return true;
  };

  const toggle = (todo: Commitment) =>
    todo.status === "done"
      ? void save(todo, { ...todo, status: "open", completedAt: null })
      : void save(todo, { ...todo, status: "done", completedAt: new Date().toISOString() }, "Nice, that's done");

  const putBack = async (todo: Commitment) => {
    const res = await actions.addCommitment(todo);
    if (!res.ok) {
      toast({ title: "Couldn't put that back", description: res.error, tone: "danger" });
      return;
    }
    putNew(res.todo);
    if (todo.status === "snoozed") await save(res.todo, { ...res.todo, status: "snoozed", snoozedUntil: todo.snoozedUntil });
  };

  const add = async (edit: TodoEdit) => {
    const res = await actions.addCommitment(edit);
    if (res.ok) {
      putNew(res.todo);
      toast({ title: "Added to your to-dos", description: res.todo.title });
    } else toast({ title: "Couldn't add that to-do", description: res.error, tone: "danger" });
    return res.ok;
  };

  const remove = async (todo: Commitment) => {
    drop(todo.id);
    removed.current.add(todo.id);
    await queue.current.get(todo.id);
    const res = await actions.removeCommitment(todo.id);
    if (res.ok) {
      toast({
        title: "To-do removed",
        description: todo.title,
        ...(todo.status === "done" ? {} : { action: { label: "Put it back", onClick: () => void putBack(todo) } }),
      });
      return;
    }
    removed.current.delete(todo.id);
    put(todo);
    toast({ title: "Couldn't remove that to-do", description: res.error, tone: "danger" });
  };

  return { todos, save, toggle, add, remove };
}
