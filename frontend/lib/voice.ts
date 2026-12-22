"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

/** Speech in and out, with the browser's own engines. Nothing here is required to use the chat. */

interface Recognition extends EventTarget {
  lang: string;
  interimResults: boolean;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onspeechend: (() => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
}

declare global {
  interface Window {
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
  }
}

export interface VoiceSettings {
  language: "en-IN" | "hi-IN";
  readAloud: boolean;
  sendAtOnce: boolean;
}
const DEFAULTS: VoiceSettings = { language: "en-IN", readAloud: false, sendAtOnce: false };
const KEY = "twiggy_voice";
const CHANGED = "twiggy-voice-changed";

let cached: { raw: string | null; value: VoiceSettings } = { raw: null, value: DEFAULTS };
function read(): VoiceSettings {
  const raw = localStorage.getItem(KEY);
  if (raw !== cached.raw) {
    try {
      cached = { raw, value: { ...DEFAULTS, ...JSON.parse(raw ?? "{}") } };
    } catch {
      cached = { raw, value: DEFAULTS };
    }
  }
  return cached.value;
}
function subscribe(notify: () => void) {
  window.addEventListener(CHANGED, notify);
  window.addEventListener("storage", notify);
  return () => {
    window.removeEventListener(CHANGED, notify);
    window.removeEventListener("storage", notify);
  };
}
export function useVoiceSettings() {
  const settings = useSyncExternalStore(subscribe, read, () => DEFAULTS);
  const save = (change: Partial<VoiceSettings>) => {
    localStorage.setItem(KEY, JSON.stringify({ ...read(), ...change }));
    window.dispatchEvent(new Event(CHANGED));
  };
  return [settings, save] as const;
}

const never = () => () => {};
export const useCanListen = () =>
  useSyncExternalStore(
    never,
    () => Boolean(window.SpeechRecognition ?? window.webkitSpeechRecognition),
    () => false,
  );
export const useCanSpeak = () =>
  useSyncExternalStore(
    never,
    () => "speechSynthesis" in window,
    () => false,
  );

const PROBLEMS: Record<string, string> = {
  "not-allowed":
    "The microphone is blocked. Allow it in your browser's site settings, or type instead.",
  "service-not-allowed": "This browser does not allow speech recognition here. Type instead.",
  "audio-capture": "No microphone was found. Connect one, or type instead.",
  "no-speech": "I did not hear anything. Press the microphone and try again.",
  network: "Speech recognition needs an internet connection. Type instead.",
  "language-not-supported": "This browser cannot recognise that language. Type instead.",
};

export type Listening = "idle" | "starting" | "listening" | "finishing";

export function useListening(
  language: string,
  onText: (text: string) => void,
  onEnd: (text: string) => void,
) {
  const [state, setState] = useState<Listening>("idle");
  const [problem, setProblem] = useState<string | null>(null);
  const current = useRef<Recognition | null>(null);
  useEffect(() => () => current.current?.abort(), []);

  const start = useCallback(() => {
    const Engine = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!Engine || current.current) return;
    const engine = new Engine();
    let heard = "";
    let failed = false;
    engine.lang = language;
    engine.interimResults = true;
    engine.addEventListener("audiostart", () => setState("listening"));
    engine.onresult = (event) => {
      heard = Array.from(event.results, (r) => r[0]?.transcript ?? "").join("");
      onText(heard);
    };
    engine.onspeechend = () => setState("finishing");
    engine.onerror = (event) => {
      failed = true;
      if (event.error !== "aborted") {
        setProblem(PROBLEMS[event.error] ?? "Speech recognition stopped. Try again, or type.");
      }
    };
    engine.onend = () => {
      current.current = null;
      setState("idle");
      if (!failed && heard.trim()) onEnd(heard.trim());
    };
    current.current = engine;
    setProblem(null);
    setState("starting");
    try {
      engine.start();
    } catch {
      current.current = null;
      setState("idle");
      setProblem("The microphone could not start. Try again, or type.");
    }
  }, [language, onText, onEnd]);

  const stop = useCallback(() => {
    setState("finishing");
    current.current?.stop();
  }, []);
  return { state, problem, start, stop, clearProblem: () => setProblem(null) };
}

export function useSpeaking() {
  const [speaking, setSpeaking] = useState<string | null>(null);
  useEffect(
    () => () => {
      if ("speechSynthesis" in window) speechSynthesis.cancel();
    },
    [],
  );

  const speak = useCallback((id: string, text: string) => {
    if (!("speechSynthesis" in window)) return;
    speechSynthesis.cancel();
    const spoken = new SpeechSynthesisUtterance(
      text.replace(/[*_#`]/g, "").replace(/₹\s?([\d,]+)/g, "$1 rupees"),
    );
    spoken.lang = /[\u0900-\u097f]/.test(text) ? "hi-IN" : "en-IN";
    const voices = speechSynthesis.getVoices();
    const base = spoken.lang.slice(0, 2);
    spoken.voice =
      voices.find((v) => v.lang.replace("_", "-") === spoken.lang) ??
      voices.find((v) => v.lang.startsWith(base)) ??
      null;
    const end = () => setSpeaking((now) => (now === id ? null : now));
    spoken.onend = end;
    spoken.onerror = end;
    setSpeaking(id);
    speechSynthesis.speak(spoken);
  }, []);

  const hush = useCallback(() => {
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    setSpeaking(null);
  }, []);
  return { speaking, speak, hush };
}
