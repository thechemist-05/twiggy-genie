import type { Metadata } from "next";
import { Logo } from "@/components/marks";
import { SignIn } from "./sign-in";

export const metadata: Metadata = { title: "Sign in" };

const SAYINGS = [
  "Kuch spicy vegetarian suggest karo",
  "₹300 ke andar kuch achha dikhao",
  "Isme peanuts toh nahi hain?",
  "A light Jain dinner, delivered in 40 minutes",
];

export default function Page() {
  return (
    <main className="min-h-dvh lg:grid lg:grid-cols-[1fr_minmax(26rem,34rem)]">
      <section className="bg-leaf-deep px-5 py-6 text-white lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:p-12">
        <Logo light />
        <h1 className="mt-6 max-w-xl text-4xl font-bold sm:text-5xl lg:mt-auto lg:text-6xl">
          Say what you feel like eating.
        </h1>
        <p className="mt-3 max-w-md text-lg text-white/85">
          Genie reads the menus, keeps to your diet and allergies, and orders only after you say
          yes.
        </p>
        <ul className="mt-8 hidden max-w-xl space-y-3 lg:mb-auto lg:block">
          {SAYINGS.map((text, i) => (
            <li
              key={text}
              className={`w-fit rounded-2xl rounded-bl-sm px-4 py-2 text-xl ${
                i === 0 ? "bg-turmeric text-ink" : "bg-white/10"
              }`}
            >
              {text}
            </li>
          ))}
        </ul>
      </section>
      <section className="px-5 py-8 lg:p-12">
        <SignIn />
      </section>
    </main>
  );
}
