"use client";

import { useState } from "react";

import { useToast } from "@/components/ui/toast";
import { actions } from "@/lib/data/actions";
import type { Commitment, CommitmentStatus } from "@/lib/data/types";

/**
 * Optimistic to-do list: the UI updates instantly, the server call follows, and a
 * failure rolls back with an error toast. Completing offers Undo.
 */
export function useTodos(initial: Commitment[]) {
  const [todos, setTodos] = useState(initial);
  const toast = useToast();

  const setStatus = async (todo: Commitment, status: CommitmentStatus) => {
    const before = todos;
    const completedAt = status === "done" ? new Date().toISOString() : null;
    setTodos((list) => list.map((t) => (t.id === todo.id ? { ...t, status, completedAt } : t)));
    const res = await actions.setCommitmentStatus(todo.id, status);
    if (!res.ok) {
      setTodos(before);
      toast({ title: "Couldn't save that change", description: "Check your connection and try again.", tone: "danger" });
      return false;
    }
    return true;
  };

  const toggle = async (todo: Commitment) => {
    const next: CommitmentStatus = todo.status === "done" ? "open" : "done";
    const saved = await setStatus(todo, next);
    if (saved && next === "done") {
      toast({
        title: "Nice, that's done",
        description: todo.title,
        action: { label: "Undo", onClick: () => void setStatus({ ...todo, status: "done" }, "open") },
      });
    }
  };

  return { todos, setTodos, toggle };
}
