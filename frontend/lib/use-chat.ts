"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, events, message } from "./api";
import { useShop } from "./shop";
import type { Cart, Conversation, Order, ToolActivity } from "./types";

export interface ChatMessage {
  key: string;
  role: "user" | "assistant";
  text: string;
  tools: ToolActivity[];
  order?: Pick<Order, "order_id" | "restaurant_name">;
}

interface Done {
  message_id: number;
  text: string;
  awaiting_approval: boolean;
}

const link = (id: string | null) =>
  window.history.replaceState(null, "", id ? `/genie?c=${id}` : "/genie");

export function useChat(onAnswer: (key: string, text: string) => void) {
  const { setCart } = useShop();
  const [id, setId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [approval, setApproval] = useState<number | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "answering">("idle");
  const [error, setError] = useState<string | null>(null);
  const count = useRef(0);
  const abort = useRef<AbortController | null>(null);
  const answered = useRef(onAnswer);
  useEffect(() => {
    answered.current = onAnswer;
  }, [onAnswer]);
  useEffect(() => () => abort.current?.abort(), []);

  const open = useCallback(async (conversationId: string) => {
    setState("loading");
    setError(null);
    try {
      const found = await api.get<Conversation>(`/conversations/${conversationId}`);
      setId(found.conversation_id);
      setMessages(found.messages.map((m) => ({ ...m, key: `saved-${m.message_id}` })));
      setApproval(found.awaiting_approval_of);
      link(found.conversation_id);
    } catch (e) {
      setError(message(e));
      link(null);
    } finally {
      setState("idle");
    }
  }, []);

  const fresh = useCallback(() => {
    setId(null);
    setMessages([]);
    setApproval(null);
    setError(null);
    link(null);
  }, []);

  const send = useCallback(
    async (text: string, approve?: number) => {
      const turn = ++count.current;
      const key = `reply-${turn}`;
      const update = (change: (reply: ChatMessage) => ChatMessage) =>
        setMessages((all) => all.map((m) => (m.key === key ? change(m) : m)));
      setMessages((all) => [
        ...all,
        { key: `said-${turn}`, role: "user", text, tools: [] },
        { key, role: "assistant", text: "", tools: [] },
      ]);
      setState("answering");
      setError(null);
      setApproval(null);
      const controller = new AbortController();
      abort.current = controller;
      let finished = false;
      try {
        const body = {
          message: text,
          ...(id && { conversation_id: id }),
          ...(approve && { approve_message_id: approve }),
        };
        for await (const { kind, data } of events("POST", "/chat", body, controller.signal)) {
          if (kind === "conversation") {
            const opened = (data as { conversation_id: string }).conversation_id;
            setId(opened);
            link(opened);
          } else if (kind === "text") {
            const { delta } = data as { delta: string };
            update((m) => ({ ...m, text: m.text + delta }));
          } else if (kind === "tool") {
            const tool = data as ToolActivity;
            update((m) => ({ ...m, tools: [...m.tools.filter((t) => t.id !== tool.id), tool] }));
          } else if (kind === "cart" || kind === "order") {
            if (kind === "order") update((m) => ({ ...m, order: data as Order }));
            setCart(await api.get<Cart>("/cart")); // the same cart every other screen shows
          } else if (kind === "done") {
            const done = data as Done;
            finished = true;
            update((m) => ({ ...m, text: done.text }));
            setApproval(done.awaiting_approval ? done.message_id : null);
            answered.current(key, done.text);
          } else if (kind === "error") {
            finished = true;
            setError((data as { message: string }).message);
          }
        }
        if (!finished) setError("The connection was lost. Open this chat again to see the answer.");
      } catch (e) {
        if (controller.signal.aborted) return;
        setError(message(e));
      } finally {
        setMessages((all) => all.filter((m) => m.key !== key || m.text || m.tools.length));
        setState("idle");
      }
    },
    [id, setCart],
  );
  return { id, messages, approval, state, error, open, fresh, send };
}
