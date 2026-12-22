"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { Field, ProfileFields, readProfile } from "@/components/profile-fields";
import { Failed } from "@/components/states";
import { api, message } from "@/lib/api";

export function SignIn() {
  const router = useRouter();
  const [joining, setJoining] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const account = { email: form.get("email"), password: form.get("password") };
    setBusy(true);
    setError(null);
    try {
      if (joining) {
        const profile = readProfile(form);
        const line1 = String(form.get("line1")).trim();
        await api.post("/auth/register", {
          ...account,
          ...profile,
          address: { label: "Home", line1, city: profile.city, is_default: true },
        });
      } else {
        await api.post("/auth/login", account);
      }
      router.replace("/");
      router.refresh();
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="mx-auto w-full max-w-md space-y-5">
      <h2 key={String(joining)} className="slide text-5xl">
        {joining ? "Create your account" : "Sign in"}
      </h2>
      <Field label="Email">
        <input name="email" type="email" className="field" required autoComplete="email" />
      </Field>
      <Field label={joining ? "Password, at least 10 characters" : "Password"}>
        <input
          name="password"
          type="password"
          className="field"
          required
          minLength={joining ? 10 : 1}
          maxLength={128}
          autoComplete={joining ? "new-password" : "current-password"}
        />
      </Field>
      {joining && (
        <>
          <ProfileFields />
          <Field label="Delivery address">
            <input
              name="line1"
              className="field"
              required
              maxLength={200}
              autoComplete="street-address"
              placeholder="Flat, building, street"
            />
          </Field>
        </>
      )}
      {error && <Failed text={error} />}
      <button type="submit" className="button-main min-h-14 w-full" disabled={busy}>
        {busy ? "One moment…" : joining ? "Create account" : "Sign in"}
      </button>
      <p className="text-center">
        {joining ? "Already have an account?" : "New here?"}{" "}
        <button
          type="button"
          className="link"
          onClick={() => {
            setJoining(!joining);
            setError(null);
          }}
        >
          {joining ? "Sign in" : "Create an account"}
        </button>
      </p>
    </form>
  );
}
