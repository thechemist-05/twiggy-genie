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
import { CartPanel } from "./cart";
import { Icon } from "./icons";
import { Plate } from "./plate";
import { RichText } from "./rich-text";
import { Title } from "./stage";
import { Failed, Loading } from "./states";

const STARTERS = [
  ["Kuch spicy vegetarian suggest karo", "Chilli Paneer"],
  ["₹300 ke andar kuch achha dikhao", "Pav Bhaji"],
  ["Something light for dinner, within 40 minutes", "Idli Sambar"],
  ["Mera order kahan tak pahucha?", "Veg Thali"],
] as const;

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

  const empty = messages.length === 0;
  return (
    <section
      data-tone="yolk"
      className="stage px-4 pt-26 sm:px-8 bar:grid bar:grid-cols-[minmax(0,1fr)_25rem] bar:gap-12 bar:px-12 bar:pt-32"
    >
      <div className="flex min-h-[calc(100svh-15rem)] flex-col bar:min-h-[calc(100svh-9.500rem)]">
        <div className="flex items-start justify-between gap-4">
          <Title
            text={empty ? "Tell Genie what you want" : "Genie"}
            className={empty ? "max-w-2xl" : "bar:text-5xl"}
          />
          {!empty && (
            <button type="button" className="button-plain" disabled={!idle} onClick={chat.fresh}>
              New chat
            </button>
          )}
        </div>
        {state === "loading" && <Loading what="this chat" />}
        {empty && idle && (
          <>
            <p className="mt-4 max-w-xl text-xl leading-snug">
              Say it in English or Hinglish. Genie looks through real menus, fills your cart and
              shows you the price. Nothing is ordered until you say yes.
            </p>
            <ul className="mt-5 grid max-w-3xl gap-2 sm:mt-7 sm:gap-3 sm:grid-cols-2">
              {STARTERS.map(([words, dish]) => (
                <li key={words}>
                  <button
                    type="button"
                    className="turns flex h-full w-full items-center gap-3 rounded-3xl bg-tofu p-2 pr-5 text-left text-lg leading-tight font-semibold transition-colors hover:bg-matcha hover:text-tofu sm:gap-4 sm:p-3 sm:text-xl"
                    onClick={() => say(words)}
                  >
                    <Plate name={dish} className="plate w-13 shrink-0 sm:w-18" />
                    {words}
                  </button>
                </li>
              ))}
            </ul>
            <Earlier onOpen={(id) => void open(id)} />
          </>
        )}
        <ol role="log" aria-label="Conversation" className="mt-7 max-w-3xl space-y-6 empty:mt-0">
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
          <div className="slide mt-6 flex max-w-3xl flex-wrap gap-3">
            <button
              type="button"
              className="button-main min-h-14 flex-1"
              onClick={() => say("Yes, place the order", approval)}
            >
              Yes, place the order
            </button>
            <button
              type="button"
              className="button-plain min-h-14"
              onClick={() => say("No, don't place it yet")}
            >
              Not yet
            </button>
          </div>
        )}
        {chat.error && <Failed text={chat.error} />}
        <div ref={end} className="h-6 scroll-mb-48" />
        <Composer text={text} setText={setText} disabled={!idle} onSend={say} />
      </div>
      <aside aria-label="Your cart so far" className="hidden pb-8 bar:block">
        <div className="sticky top-32 max-h-[calc(100svh-10rem)] overflow-y-auto">
          <h2 className="mb-4 text-3xl">In your cart</h2>
          <CartPanel />
        </div>
      </aside>
    </section>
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
      <li className="slide ml-auto w-fit max-w-[85%] rounded-3xl rounded-br-md bg-matcha px-5 py-3 text-xl leading-snug whitespace-pre-wrap text-tofu">
        <span className="sr-only">You: </span>
        {m.text}
      </li>
    );
  }
  return (
    <li className="max-w-[62ch] text-xl leading-snug">
      <span className="sr-only">Genie: </span>
      {m.tools.length > 0 && (
        <ul className="mb-4 space-y-1 text-lg">
          {m.tools.map((t) => (
            <li key={t.id} className="flex items-start gap-2.5">
              {t.status === "running" ? (
                <span className="mt-1 size-4 shrink-0 animate-spin rounded-full border-3 border-dotted border-matcha" />
              ) : (
                <Icon
                  name={t.status === "failed" ? "close" : "tick"}
                  className="mt-0.5 size-5 shrink-0"
                />
              )}
              <span>
                <strong>{t.label}</strong>
                {t.status === "running" ? "…" : t.summary && `: ${t.summary}`}
              </span>
            </li>
          ))}
        </ul>
      )}
      {m.text && <RichText text={m.text} />}
      {waiting && !m.text && !m.tools.some((t) => t.status === "running") && (
        <p role="status" className="font-semibold">
          Thinking…
        </p>
      )}
      {m.order && (
        <Link href={`/orders/${m.order.order_id}`} className="button-main mt-4">
          Track this order
        </Link>
      )}
      {canSpeak && !waiting && m.text && (
        <button
          type="button"
          className="mt-2 min-h-8 text-lg font-semibold underline underline-offset-4"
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
      className="sticky bottom-26 z-10 mt-auto mb-6 max-w-3xl rounded-[2rem] border-2 border-matcha bg-tofu p-1 outline-matcha focus-within:outline-3 bar:bottom-6"
      onSubmit={(e) => {
        e.preventDefault();
        if (!disabled && !active) onSend(text);
      }}
    >
      <p role="status" className="px-5 pt-2 font-semibold empty:hidden">
        {LISTENING[mic.state]}
      </p>
      {mic.problem && (
        <p role="alert" className="px-5 pt-2 font-semibold text-hot">
          {mic.problem}
        </p>
      )}
      <div className="flex items-end gap-2">
        <label className="min-w-0 flex-1">
          <span className="sr-only">Message to Genie</span>
          <textarea
            ref={input}
            rows={1}
            className="field-sizing-content block max-h-40 min-h-13 w-full resize-none bg-transparent px-5 py-3 text-xl outline-none placeholder:text-[#46614f]"
            placeholder="Kya khaana hai?"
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
            className={`grid size-13 shrink-0 place-items-center rounded-full transition-colors disabled:opacity-50 ${active ? "animate-pulse bg-ember text-tofu" : "hover:bg-cream"}`}
            aria-label={active ? "Stop listening" : "Speak"}
            disabled={disabled && !active}
            onClick={active ? mic.stop : mic.start}
          >
            <Icon name={active ? "close" : "mic"} />
          </button>
        )}
        <button
          type="submit"
          className="button-main min-h-13"
          disabled={disabled || active || !text.trim()}
        >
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
    <section className="mt-10 max-w-3xl">
      <h2 className="text-3xl">Earlier chats</h2>
      <ul className="mt-2 divide-y-2 divide-line">
        {data.map((c) => (
          <li key={c.conversation_id} className="flex items-center gap-3">
            <button
              type="button"
              className="min-w-0 flex-1 py-3 text-left underline-offset-4 hover:underline"
              onClick={() => onOpen(c.conversation_id)}
            >
              <span className="block truncate text-xl font-semibold">{c.title}</span>
              <span className="text-base">
                {date(c.updated_at)}, {time(c.updated_at)}
              </span>
            </button>
            <button
              type="button"
              className="button-plain small"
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
