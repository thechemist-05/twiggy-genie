import type { Page } from "@playwright/test";
import { advance, cart, DOSA, expect, orders, say, test } from "./helpers";

test("ask, approve, then follow the order to the door @clock", async ({ user }) => {
  await user.goto("/");
  await user.getByLabel("Tell Genie what you want to eat").fill("Kuch suggest karo");
  await user.getByRole("button", { name: "Ask Genie" }).click();
  await expect(user.getByText(/^Searching restaurants: Found/)).toBeVisible();
  await expect(user.getByText("<b>not bold</b>")).toBeVisible(); // markup from a model stays text

  await say(user, "order that dosa");
  const yes = user.getByRole("button", { name: "Yes, place the order" });
  await expect(yes).toBeVisible();
  await expect((await cart(user)).getByLabel("1 in cart")).toBeVisible();
  if (await user.getByRole("dialog").isVisible()) await user.keyboard.press("Escape");
  expect(await orders(user)).toEqual([]);

  await user.reload(); // the chat and the waiting question are still there
  await expect(user.getByText("order that dosa")).toBeVisible();
  await yes.click();
  await user.getByRole("link", { name: "Track this order" }).click();
  await expect(user.getByRole("heading", { name: /Order placed|Accepted/ })).toBeVisible();
  expect(await orders(user)).toHaveLength(1);

  await expect(user.getByText("This page updates by itself.")).toBeVisible();
  await expect(async () => {
    await advance(5);
    await expect(user.getByRole("heading", { name: "Delivered" })).toBeVisible({ timeout: 1500 });
  }).toPass({ timeout: 25_000 });
  const progress = user.getByRole("region", { name: "Order progress" });
  await expect(progress.getByRole("time")).toHaveCount(5);
});

test("'not yet' places nothing, and a changed cart voids the question", async ({ user }) => {
  await user.goto("/genie");
  await say(user, "order that dosa");
  await user.getByRole("button", { name: "Not yet" }).click();
  await expect(user.getByRole("button", { name: "Not yet" })).toHaveCount(0);
  await expect(user.getByLabel("Message to Genie")).toBeEditable();
  expect(await orders(user)).toEqual([]);

  await say(user, "order that dosa");
  await expect(user.getByRole("button", { name: "Yes, place the order" })).toBeVisible();
  await (await cart(user)).getByRole("button", { name: `One more ${DOSA}` }).click();
  await expect((await cart(user)).getByLabel("3 in cart")).toBeVisible();
  if (await user.getByRole("dialog").isVisible()) await user.keyboard.press("Escape");
  await user.getByRole("button", { name: "Yes, place the order" }).click();
  await expect(user.getByText(/not placed/)).toBeVisible();
  expect(await orders(user)).toEqual([]);
});

test("a large order in chat asks twice", async ({ user }) => {
  await user.goto("/genie");
  await say(user, "a feast please");
  const yes = user.getByRole("button", { name: "Yes, place the order" });
  await yes.click();
  await expect(user.getByText("This order is not placed yet.")).toBeVisible();
  expect(await orders(user)).toEqual([]);
  await yes.click();
  await expect(user.getByRole("link", { name: "Track this order" })).toBeVisible();
  expect(await orders(user)).toHaveLength(1);
});

test("problems are shown and the chat goes on; earlier chats open and delete", async ({ user }) => {
  await user.goto("/genie");
  await say(user, "scripted outage");
  await expect(user.getByRole("log").getByRole("listitem")).toHaveCount(2);
  await expect(user.getByLabel("Message to Genie")).toBeEditable();

  await user.route("**/api/chat", (route) => route.abort());
  await say(user, "hello");
  await expect(user.getByText("You seem to be offline.")).toBeVisible();
  await user.unroute("**/api/chat");
  await say(user, "hello again");
  await expect(user.getByText("Tell me what you feel like eating.")).toBeVisible();

  await user.getByRole("button", { name: "New chat" }).click();
  await user.getByRole("button", { name: /^scripted outage/ }).click();
  await expect(user.getByText("hello again")).toBeVisible();
  await user.getByRole("button", { name: "New chat" }).click();
  await user.getByRole("button", { name: "Delete the chat scripted outage" }).click();
  await expect(user.getByRole("button", { name: /^scripted outage/ })).toHaveCount(0);
});

/** Chrome's recogniser needs a person and a network service, so the page gets a stand-in for it.
 * This checks our handling of its events, not the recognition itself. */
async function fakeSpeech(page: Page, outcome: { words?: string; error?: string }) {
  await page.addInitScript((result) => {
    const spoken: string[] = [];
    class Recogniser extends EventTarget {
      lang = "";
      onresult?: (e: unknown) => void;
      onspeechend?: () => void;
      onerror?: (e: unknown) => void;
      onend?: () => void;
      start() {
        Object.assign(window, { heardIn: this.lang });
        setTimeout(() => {
          this.dispatchEvent(new Event("audiostart"));
          if (result.words) this.onresult?.({ results: [[{ transcript: result.words }]] });
        }, 100);
        if (result.error) {
          setTimeout(() => {
            this.onerror?.({ error: result.error });
            this.onend?.();
          }, 300);
        }
      }
      stop() {
        this.onspeechend?.();
        setTimeout(() => this.onend?.(), 100);
      }
      abort() {}
    }
    Object.assign(window, { SpeechRecognition: Recogniser, spoken });
    speechSynthesis.speak = (u) => void spoken.push(`${u.lang}: ${u.text}`);
  }, outcome);
}

test("speak to Genie, check the words, send, and hear the answer", async ({ user }) => {
  await fakeSpeech(user, { words: "Kuch suggest karo" });
  await user.goto("/settings");
  await user.getByLabel("I speak in").selectOption("hi-IN");
  await user.getByText("Read Genie's answers aloud").click();
  await user.goto("/genie");
  await user.getByRole("button", { name: "Speak" }).click();
  await expect(user.getByText("Listening. Speak now.")).toBeVisible();
  const box = user.getByLabel("Message to Genie");
  await expect(box).toHaveValue("Kuch suggest karo");
  await user.getByRole("button", { name: "Stop listening" }).click();
  await expect(box).toBeEditable();
  await box.press("Enter");
  await expect(user.getByRole("button", { name: "Stop reading" })).toBeVisible();
  const { heardIn, spoken } = await user.evaluate(() => {
    const seen = window as unknown as { heardIn: string; spoken: string[] };
    return { heardIn: seen.heardIn, spoken: seen.spoken };
  });
  expect(heardIn).toBe("hi-IN");
  expect(spoken[0]).toContain("201 rupees");
  expect(spoken[0]).not.toContain("**");
});

test("a blocked microphone is explained and typing still works", async ({ user }) => {
  await fakeSpeech(user, { error: "not-allowed" });
  await user.goto("/genie");
  await user.getByRole("button", { name: "Speak" }).click();
  await expect(user.getByText(/The microphone is blocked/)).toBeVisible();
  await say(user, "hello");
  await expect(user.getByText("Tell me what you feel like eating.")).toBeVisible();
});
