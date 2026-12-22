"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, message } from "@/lib/api";
import { date, time } from "@/lib/format";
import { useShop } from "@/lib/shop";
import { type ChatMessage, useChat } from "@/lib/use-chat";
import { useLoad } from "@/lib/use-load";
import {
  useCanListen,
  useCanSpeak,
  useListening,
  useSpeaking,
  useVoiceSettings,
} from "@/lib/voice";
import { RichText } from "./rich-text";
import { Failed, Loading } from "./states";

const STARTERS = [
  "Kuch spicy vegetarian suggest karo",
  "₹300 ke andar kuch achha dikhao",
  "Something light for dinner, within 40 minutes",
  "Mera order kahan tak pahucha?",
];

export function GenieChat() {
  const params = useSearchParams();
  const [voice] = useVoiceSettings();
  const { speaking, speak, hush } = useSpeaking();
  const [text, setText] = useState("");
  const answered = useCallback(
    (key: string, answer: string) => {
      if (voice.readAloud) speak(key, answer);
    },
    [voice.readAloud, speak],
  );
  const chat = useChat(answered);
  const { open, send, state, messages, approval } = chat;
  const idle = state === "idle";

  const say = useCallback(
    (words: string, approve?: number) => {
      if (!words.trim()) return;
      hush();
      setText("");
      void send(words.trim(), approve);
    },
    [hush, send],
  );

  // Arriving with a question from another page, or with a link to an earlier chat.
  const arrived = useRef(false);
  useEffect(() => {
    if (arrived.current) return;
    // Deferred, because in development React mounts everything twice and the first is discarded.
    const timer = setTimeout(() => {
      arrived.current = true;
      const [question, earlier] = [params.get("say"), params.get("c")];
      if (question) say(question);
      else if (earlier) void open(earlier);
    });
    return () => clearTimeout(timer);
  }, [params, say, open]);

  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (messages.length) end.current?.scrollIntoView({ block: "end" });
  }, [messages, approval]);

  return (
    <div className="flex min-h-[calc(100dvh-11rem)] flex-col lg:min-h-[calc(100dvh-7rem)]">
      <div className="flex items-start justify-between gap-3">
        <h1 className="text-3xl font-bold">Genie</h1>
        {messages.length > 0 && (
          <button type="button" className="button-plain" disabled={!idle} onClick={chat.fresh}>
            New chat
          </button>
        )}
      </div>
      {state === "loading" && <Loading what="this chat" />}
      {messages.length === 0 && state === "idle" && (
        <div className="mt-2">
          <p className="max-w-prose text-soft">
            Say what you want in English or Hinglish. Genie looks through real menus, fills your
            cart and shows you the price. Nothing is ordered until you say yes.
          </p>
          <ul className="mt-4 flex flex-wrap gap-2">
            {STARTERS.map((s) => (
              <li key={s}>
                <button
                  type="button"
                  className="rounded-2xl rounded-br-sm bg-leaf-tint px-4 py-2 text-left hover:bg-turmeric-tint"
                  onClick={() => say(s)}
                >
                  {s}
                </button>
              </li>
            ))}
          </ul>
          <Earlier onOpen={(id) => void open(id)} />
        </div>
      )}
      <ol role="log" aria-label="Conversation" className="mt-4 space-y-5">
        {messages.map((m, i) => (
          <Message
            key={m.key}
            message={m}
            waiting={state === "answering" && i === messages.length - 1}
            speaking={speaking === m.key}
            onSpeak={() => (speaking === m.key ? hush() : speak(m.key, m.text))}
          />
        ))}
      </ol>
      {approval !== null && idle && (
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            className="button-main"
            onClick={() => say("Yes, place the order", approval)}
          >
            Yes, place the order
          </button>
          <button
            type="button"
            className="button-plain"
            onClick={() => say("No, don't place it yet")}
          >
            Not yet
          </button>
        </div>
      )}
      {chat.error && <Failed text={chat.error} />}
      <div ref={end} className="h-4 scroll-mb-40" />
      <Composer text={text} setText={setText} disabled={!idle} onSend={say} />
    </div>
  );
}

function Message(props: {
  message: ChatMessage;
  waiting: boolean;
  speaking: boolean;
  onSpeak: () => void;
}) {
  const { message: m, waiting } = props;
  const canSpeak = useCanSpeak();
  if (m.role === "user") {
    return (
      <li className="ml-auto w-fit max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-leaf px-4 py-2 text-white">
        <span className="sr-only">You: </span>
        {m.text}
      </li>
    );
  }
  return (
    <li className="max-w-prose">
      <span className="sr-only">Genie: </span>
      {m.tools.length > 0 && (
        <ul className="mb-2 border-l-4 border-turmeric pl-3 text-base text-soft">
          {m.tools.map((t) => (
            <li key={t.id}>
              {t.label}
              {t.status === "running" ? "…" : t.summary && `: ${t.summary}`}
            </li>
          ))}
        </ul>
      )}
      {m.text && <RichText text={m.text} />}
      {waiting && !m.text && !m.tools.some((t) => t.status === "running") && (
        <p role="status" className="text-soft">
          Thinking…
        </p>
      )}
      {m.order && (
        <Link href={`/orders/${m.order.order_id}`} className="button-main mt-3">
          Track this order
        </Link>
      )}
      {canSpeak && !waiting && m.text && (
        <button
          type="button"
          className="mt-1 min-h-8 text-base text-leaf underline underline-offset-2"
          onClick={props.onSpeak}
        >
          {props.speaking ? "Stop reading" : "Read aloud"}
        </button>
      )}
    </li>
  );
}

const LISTENING = {
  idle: "",
  starting: "Starting the microphone…",
  listening: "Listening. Speak now.",
  finishing: "Writing down what you said…",
};

function Composer(props: {
  text: string;
  setText: (text: string) => void;
  disabled: boolean;
  onSend: (text: string) => void;
}) {
  const { text, setText, disabled, onSend } = props;
  const [voice] = useVoiceSettings();
  const canListen = useCanListen();
  const input = useRef<HTMLTextAreaElement>(null);
  const heard = useCallback(
    (words: string) => {
      if (voice.sendAtOnce) onSend(words);
      else input.current?.focus();
    },
    [voice.sendAtOnce, onSend],
  );
  const mic = useListening(voice.language, setText, heard);
  const active = mic.state !== "idle";
  return (
    <form
      className="sticky bottom-20 mt-auto rounded-xl border border-line bg-card p-2 focus-within:border-leaf lg:bottom-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (!disabled && !active) onSend(text);
      }}
    >
      <p role="status" className="px-2 text-base font-semibold text-leaf empty:hidden">
        {LISTENING[mic.state]}
      </p>
      {mic.problem && (
        <p role="alert" className="px-2 text-base text-chilli">
          {mic.problem}
        </p>
      )}
      <div className="flex items-end gap-2">
        <label className="min-w-0 flex-1">
          <span className="sr-only">Message to Genie</span>
          <textarea
            ref={input}
            rows={1}
            className="field-sizing-content block max-h-40 min-h-11 w-full resize-none px-2 py-2 outline-none placeholder:text-soft"
            placeholder="Ask Genie"
            value={text}
            maxLength={2000}
            readOnly={active}
            onChange={(e) => {
              setText(e.target.value);
              mic.clearProblem();
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
          />
        </label>
        {canListen && (
          <button
            type="button"
            className={`button w-11 px-0 ${active ? "bg-chilli text-white" : "text-leaf hover:bg-leaf-tint"}`}
            aria-label={active ? "Stop listening" : "Speak"}
            disabled={disabled && !active}
            onClick={active ? mic.stop : mic.start}
          >
            <svg
              viewBox="0 0 24 24"
              className="size-6"
              fill="none"
              stroke="currentColor"
              aria-hidden
            >
              <path
                d="M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3ZM6 11a6 6 0 0 0 12 0M12 17v4"
                strokeWidth="2"
                strokeLinecap="round"
              />
            </svg>
          </button>
        )}
        <button type="submit" className="button-main" disabled={disabled || active || !text.trim()}>
          Send
        </button>
      </div>
    </form>
  );
}

interface Summary {
  conversation_id: string;
  title: string;
  updated_at: string;
}

function Earlier({ onOpen }: { onOpen: (id: string) => void }) {
  const { data, setData } = useLoad<Summary[]>("/conversations");
  const { tell } = useShop();
  if (!data?.length) return null;
  async function remove(id: string) {
    try {
      await api.delete(`/conversations/${id}`);
      setData((data ?? []).filter((c) => c.conversation_id !== id));
    } catch (e) {
      tell(message(e));
    }
  }
  return (
    <section className="mt-8">
      <h2 className="text-xl font-bold">Earlier chats</h2>
      <ul className="mt-1 divide-y divide-line">
        {data.map((c) => (
          <li key={c.conversation_id} className="flex items-center gap-3">
            <button
              type="button"
              className="min-w-0 flex-1 py-3 text-left hover:underline"
              onClick={() => onOpen(c.conversation_id)}
            >
              <span className="block truncate">{c.title}</span>
              <span className="text-base text-soft">
                {date(c.updated_at)}, {time(c.updated_at)}
              </span>
            </button>
            <button
              type="button"
              className="button text-soft hover:text-chilli"
              aria-label={`Delete the chat ${c.title}`}
              onClick={() => void remove(c.conversation_id)}
            >
              Delete
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
