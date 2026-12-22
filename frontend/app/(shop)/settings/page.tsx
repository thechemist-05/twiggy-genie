"use client";

import { type FormEvent, useState } from "react";
import { ProfileFields, readProfile } from "@/components/profile-fields";
import { Failed, Loading } from "@/components/states";
import { api, message } from "@/lib/api";
import { rupees } from "@/lib/format";
import { useShop } from "@/lib/shop";
import { CITIES, type Memory, type Profile, type Usual } from "@/lib/types";
import { useLoad } from "@/lib/use-load";
import { useCanListen, useCanSpeak, useVoiceSettings } from "@/lib/voice";

export default function Page() {
  const { profile, tell } = useShop();
  if (!profile) return <Loading what="your settings" />;

  async function signOut() {
    try {
      await api.post("/auth/logout");
      window.location.assign(new URL("/welcome", window.location.origin));
    } catch (e) {
      tell(message(e));
    }
  }

  return (
    <div className="max-w-2xl space-y-12">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold sm:text-4xl">Settings</h1>
          <p className="text-soft">{profile.email}</p>
        </div>
        <button type="button" className="button-plain" onClick={() => void signOut()}>
          Sign out
        </button>
      </div>
      <Food profile={profile} />
      <Addresses profile={profile} />
      <Remembered />
      <Voice />
    </div>
  );
}

function Food({ profile }: { profile: Profile }) {
  const { reload } = useShop();
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const changes = readProfile(new FormData(event.currentTarget));
    setState("saving");
    setError(null);
    try {
      await api.patch<Profile>("/me", changes);
      await reload(); // the cart's warnings depend on the profile
      setState("saved");
    } catch (e) {
      setError(message(e));
      setState("idle");
    }
  }
  return (
    <section>
      <h2 className="text-2xl font-bold">You and your food</h2>
      <form
        className="mt-3 space-y-5"
        onSubmit={(e) => void save(e)}
        onChange={() => state === "saved" && setState("idle")}
      >
        <ProfileFields values={profile} />
        {error && <Failed text={error} />}
        <div className="flex items-center gap-3">
          <button type="submit" className="button-main" disabled={state === "saving"}>
            {state === "saving" ? "Saving…" : "Save changes"}
          </button>
          <span role="status">{state === "saved" && "Saved."}</span>
        </div>
      </form>
    </section>
  );
}

function Addresses({ profile }: { profile: Profile }) {
  const { reload, tell } = useShop();
  const [busy, setBusy] = useState(false);
  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    try {
      await action();
      await reload();
      return true;
    } catch (e) {
      tell(message(e));
      return false;
    } finally {
      setBusy(false);
    }
  }
  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const form = new FormData(element);
    const address = {
      label: String(form.get("label")).trim(),
      line1: String(form.get("line1")).trim(),
      city: form.get("city"),
      is_default: profile.addresses.length === 0,
    };
    if (await run(() => api.post("/me/addresses", address))) element.reset();
  }
  return (
    <section id="addresses">
      <h2 className="text-2xl font-bold">Delivery addresses</h2>
      <p className="text-soft">
        Delivery times are measured from the centre of the city, not from your door.
      </p>
      <ul className="mt-3 divide-y divide-line">
        {profile.addresses.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-2 py-3">
            <p className="min-w-48 flex-1">
              <span className="font-semibold">{a.label}</span>
              {a.is_default && <span className="text-soft"> (used by default)</span>}
              <span className="block text-soft">
                {a.line1}, {a.city}
              </span>
            </p>
            {!a.is_default && (
              <button
                type="button"
                className="button-plain"
                disabled={busy}
                onClick={() => void run(() => api.post(`/me/addresses/${a.id}/default`))}
              >
                Use by default
              </button>
            )}
            <button
              type="button"
              className="button-plain"
              disabled={busy}
              aria-label={`Remove the address ${a.label}`}
              onClick={() => void run(() => api.delete(`/me/addresses/${a.id}`))}
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
      <form
        className="mt-3 grid gap-2 sm:grid-cols-[7rem_1fr_9rem_auto]"
        onSubmit={(e) => void add(e)}
      >
        <input
          name="label"
          className="field"
          required
          maxLength={40}
          placeholder="Work"
          aria-label="Name for the address"
        />
        <input
          name="line1"
          className="field"
          required
          maxLength={200}
          placeholder="Flat, building, street"
          aria-label="Address"
        />
        <select name="city" className="field" aria-label="City" defaultValue={profile.city}>
          {CITIES.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <button type="submit" className="button-plain" disabled={busy}>
          Add
        </button>
      </form>
    </section>
  );
}

function Remembered() {
  const { tell } = useShop();
  const { data, error, setData, retry } = useLoad<Memory>("/me/memory");
  const [busy, setBusy] = useState(false);
  async function run(action: () => Promise<Memory>) {
    setBusy(true);
    try {
      setData(await action());
    } catch (e) {
      tell(message(e));
    } finally {
      setBusy(false);
    }
  }
  const path = (u: Usual) => `/me/memory/usuals/${u.restaurant_id}`;
  const change = (u: Usual, dishId: string, by: number) =>
    run(() =>
      api.put<Memory>(path(u), {
        items: u.items
          .map((i) => ({
            dish_id: i.dish_id,
            quantity: i.quantity + (i.dish_id === dishId ? by : 0),
          }))
          .filter((i) => i.quantity > 0),
      }),
    );
  return (
    <section id="memory">
      <h2 className="text-2xl font-bold">What Genie remembers</h2>
      <p className="text-soft">
        Your usual at each restaurant comes from orders you really placed. Only you can see it.
      </p>
      {error && <Failed text={error} retry={retry} />}
      {!data && !error && <Loading what="your usual orders" />}
      {data && (
        <>
          <Switch
            label="Remember my usual orders"
            checked={data.enabled}
            disabled={busy}
            onChange={(enabled) => void run(() => api.patch<Memory>("/me/memory", { enabled }))}
          />
          {data.enabled && data.usuals.length === 0 && (
            <p className="mt-2">Nothing yet. Your first order will appear here.</p>
          )}
          <ul className="mt-2 divide-y divide-line">
            {data.usuals.map((u) => (
              <li key={u.restaurant_id} className="py-3">
                <div className="flex items-center gap-3">
                  <p className="flex-1">
                    <span className="font-semibold">{u.restaurant_name}</span>
                    <span className="block text-base text-soft">
                      Ordered from {u.times_ordered === 1 ? "once" : `${u.times_ordered} times`}
                      {u.edited && ", changed by you"}
                    </span>
                  </p>
                  <button
                    type="button"
                    className="button-plain"
                    disabled={busy}
                    aria-label={`Forget the usual from ${u.restaurant_name}`}
                    onClick={() => void run(() => api.delete<Memory>(path(u)))}
                  >
                    Forget
                  </button>
                </div>
                <ul className="mt-1">
                  {u.items.map((i) => (
                    <li key={i.dish_id} className="flex items-center gap-3 py-1">
                      <span className="flex-1">
                        {i.quantity} × {i.name}, {rupees(i.price * i.quantity)}
                      </span>
                      <button
                        type="button"
                        className="button-plain min-h-9 w-9 px-0"
                        disabled={busy || (u.items.length === 1 && i.quantity === 1)}
                        aria-label={`One less ${i.name} in your usual`}
                        onClick={() => void change(u, i.dish_id, -1)}
                      >
                        −
                      </button>
                      <button
                        type="button"
                        className="button-plain min-h-9 w-9 px-0"
                        disabled={busy}
                        aria-label={`One more ${i.name} in your usual`}
                        onClick={() => void change(u, i.dish_id, 1)}
                      >
                        +
                      </button>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function Voice() {
  const [settings, save] = useVoiceSettings();
  const canListen = useCanListen();
  const canSpeak = useCanSpeak();
  return (
    <section id="voice">
      <h2 className="text-2xl font-bold">Voice</h2>
      <p className="text-soft">
        {canListen
          ? "Your browser turns speech into text. Some browsers, such as Chrome, send the sound to their maker to do this. Twiggy Genie receives only the text."
          : "This browser cannot turn speech into text. You can type everything instead."}
      </p>
      <div className="mt-3 space-y-1">
        <label className="flex flex-wrap items-center gap-3">
          <span className="font-semibold">I speak in</span>
          <select
            className="field w-auto"
            disabled={!canListen}
            value={settings.language}
            onChange={(e) => save({ language: e.target.value === "hi-IN" ? "hi-IN" : "en-IN" })}
          >
            <option value="en-IN">English or Hinglish</option>
            <option value="hi-IN">Hindi</option>
          </select>
        </label>
        <Switch
          label="Send as soon as I stop speaking"
          checked={settings.sendAtOnce}
          disabled={!canListen}
          onChange={(sendAtOnce) => save({ sendAtOnce })}
        />
        <Switch
          label="Read Genie's answers aloud"
          checked={settings.readAloud}
          disabled={!canSpeak}
          onChange={(readAloud) => save({ readAloud })}
        />
      </div>
    </section>
  );
}

function Switch(props: {
  label: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (on: boolean) => void;
}) {
  return (
    <label className="flex min-h-11 w-fit cursor-pointer items-center gap-3 has-disabled:opacity-60">
      <input
        type="checkbox"
        role="switch"
        className="peer sr-only"
        checked={props.checked}
        disabled={props.disabled}
        onChange={(e) => props.onChange(e.target.checked)}
      />
      <span
        aria-hidden
        className="flex h-7 w-12 items-center rounded-full bg-soft p-1 transition-colors peer-checked:bg-leaf peer-checked:*:translate-x-5 peer-focus-visible:outline-3 peer-focus-visible:outline-turmeric"
      >
        <span className="size-5 rounded-full bg-white transition-transform" />
      </span>
      <span className="font-semibold">{props.label}</span>
    </label>
  );
}
