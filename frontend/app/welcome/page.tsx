import type { Metadata } from "next";
import { Logo } from "@/components/marks";
import { Plate } from "@/components/plate";
import { ThemeSwitch } from "@/components/shell";
import { Title } from "@/components/stage";
import { CUISINE_DISH } from "@/lib/types";
import { SignIn } from "./sign-in";

export const metadata: Metadata = { title: "Sign in" };

const RING = Object.values(CUISINE_DISH);

export default function Page() {
  return (
    <main className="mx-auto min-h-dvh max-w-[100rem] p-2 sm:p-3 bar:grid bar:grid-cols-[minmax(0,1fr)_minmax(26rem,36rem)]">
      <section
        data-tone="matcha"
        className="stage h-[29rem] sm:h-[36rem] bar:sticky bar:top-3 bar:h-[calc(100dvh-1.5rem)] bar:min-h-[38rem]"
      >
        {/* One plate from each cuisine, set around the edge of a round table. */}
        <div
          aria-hidden
          className="absolute top-[68%] left-1/2 w-[max(108%,36rem)] -translate-x-1/2 bar:top-[59%] bar:w-[min(108%,62rem)]"
        >
          <div className="arrive relative aspect-square rounded-full bg-ember">
            {RING.map((dish, i) => (
              <div
                key={dish}
                className="absolute inset-0"
                style={{ rotate: `${i * 45 - 22.5}deg` }}
              >
                <div className="turns mx-auto w-[25%] -translate-y-[38%]">
                  <Plate name={dish} className="plate" />
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="relative px-6 pt-7 sm:px-10 bar:px-12 bar:pt-10">
          <Logo />
          <Title
            text="Say what you feel like eating."
            className="mt-9 max-w-3xl bar:mt-[7vh] bar:text-[clamp(3rem,5.4vw,5.500rem)]"
          />
          <p className="mt-4 max-w-md text-xl leading-snug">
            Genie reads the menus, keeps to your diet and allergies, and orders only after you say
            yes.
          </p>
        </div>
      </section>
      <section className="relative flex flex-col px-3 pt-5 pb-14 sm:px-10 bar:px-14">
        <div className="mb-8 self-end rounded-full border-2 border-line">
          <ThemeSwitch />
        </div>
        <div className="my-auto">
          <SignIn />
        </div>
      </section>
    </main>
  );
}
