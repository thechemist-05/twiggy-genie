import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { addDosa, cart, DOSA, expect, orders, PASSWORD, test } from "./helpers";

test("join, sign out and sign in again", async ({ page }, info) => {
  const email = `join-${info.testId}-${Date.now()}@example.com`;
  await page.goto("/");
  await expect(page).toHaveURL(/welcome/);
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^Password/).fill(PASSWORD);
  await page.getByLabel("Your name").fill("Ravi");
  await page.getByLabel("City").selectOption("Pune");
  await page.getByLabel("Jain").check();
  await page.getByLabel("Delivery address").fill("5 FC Road");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "What do you feel like, Ravi?" })).toBeVisible();
  await expect(page.getByRole("heading", { name: /near you in Pune/ })).toBeVisible();

  await page.goto("/settings");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/welcome/);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("the wrong password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toBeVisible();
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: /feel like, Ravi/ })).toBeVisible();
});

test("page scripts cannot read the session, and other sites cannot use it", async ({ user }) => {
  await user.goto("/");
  await expect(user.getByRole("heading", { name: /feel like/ })).toBeVisible();
  const seen = await user.evaluate(() => [document.cookie, JSON.stringify(localStorage)]);
  expect(seen).toEqual(["", "{}"]);
  const session = (await user.context().cookies()).find((c) => c.name === "twiggy_session");
  expect(session).toMatchObject({ httpOnly: true, sameSite: "Lax" });
  for (const origin of ["https://evil.example", "null", undefined]) {
    const reply = await user.request.delete("/api/cart", { headers: origin ? { origin } : {} });
    expect(reply.status()).toBe(403);
  }
});

test("search and filters narrow the list and survive a reload", async ({ user }) => {
  await user.goto("/");
  const status = user.getByText(/restaurants? ha(s|ve) dishes that fit/);
  await expect(status).toBeVisible();
  const before = await status.textContent();
  await user.getByRole("radio", { name: "Desserts" }).click();
  await expect(status).not.toHaveText(String(before));
  await user.reload();
  await expect(user.getByRole("radio", { name: "Desserts" })).toBeChecked();
  await user.getByLabel("Search dishes and restaurants").fill("zzzz");
  await user.getByRole("button", { name: "Search" }).click();
  await expect(user.getByText("No restaurant has a dish that fits.")).toBeVisible();
  await user.getByRole("link", { name: "Clear the filters" }).click();
  await expect(status).toHaveText(String(before));
});

test("dishes that break the diet or an allergy cannot be added", async ({ user }) => {
  await user.goto("/restaurants/R001");
  await expect(user.getByRole("heading", { name: "Not for you" })).toBeVisible();
  const lemonRice = user
    .getByRole("listitem")
    .filter({ hasText: /Lemon Rice/ })
    .first();
  await expect(lemonRice).toContainText("peanut");
  await expect(lemonRice.getByRole("button")).toHaveCount(0);
});

test("the cart follows the backend: quantity, removal, another restaurant", async ({ user }) => {
  await addDosa(user);
  await user
    .getByRole("main")
    .getByRole("button", { name: `One more ${DOSA}` })
    .click();
  await expect((await cart(user)).getByText("₹686").last()).toBeVisible();
  await user.reload();
  let panel = await cart(user);
  await expect(panel.getByLabel("2 in cart")).toBeVisible();
  await panel.getByRole("button", { name: `One less ${DOSA}` }).click();
  await panel.getByRole("button", { name: `Remove ${DOSA}` }).click();
  await expect(panel.getByText("Nothing here yet")).toBeVisible();

  await addDosa(user);
  const search = await (await user.request.get("/api/restaurants?limit=5")).json();
  const other = search.restaurants.find(
    (r: { restaurant_id: string }) => r.restaurant_id !== "R001",
  );
  await user.goto(`/restaurants/${other.restaurant_id}`);
  await user.getByRole("button", { name: /^Add / }).first().click();
  await user.getByRole("dialog").getByRole("button", { name: "Keep my cart" }).click();
  await user.getByRole("button", { name: /^Add / }).first().click();
  await user.getByRole("dialog").getByRole("button", { name: "Empty and add" }).click();
  panel = await cart(user);
  await expect(panel.getByRole("link", { name: other.name })).toBeVisible();
  await expect(panel.getByText(DOSA)).toHaveCount(0);
});

test("a large order needs two confirmations", async ({ user }) => {
  await addDosa(user);
  await user.request.patch("/api/cart/items/D0001", {
    headers: { origin: "http://localhost:3100" },
    data: { quantity: 6 },
  });
  await user.reload();
  await (await cart(user)).getByRole("button", { name: "Review order" }).click();
  await user.getByRole("button", { name: "Place order, ₹2,058" }).click();
  await expect(user.getByRole("heading", { name: "Confirm a large order" })).toBeVisible();
  expect(await orders(user)).toEqual([]);
  await user.getByRole("button", { name: "Yes, order for ₹2,058" }).click();
  await expect(user.getByRole("heading", { name: "Order placed. Thank you!" })).toBeVisible();
  expect(await orders(user)).toHaveLength(1);
});

test("a cart changed elsewhere is not ordered by mistake", async ({ user }) => {
  await addDosa(user);
  await (await cart(user)).getByRole("button", { name: "Review order" }).click();
  await expect(user.getByRole("button", { name: "Place order, ₹343" })).toBeVisible();
  await user.request.patch("/api/cart/items/D0001", {
    headers: { origin: "http://localhost:3100" },
    data: { quantity: 3 },
  });
  await user.getByRole("button", { name: "Place order, ₹343" }).click();
  await expect(user.getByRole("dialog", { name: "Check your order" })).toContainText(
    "A later change or preview replaced this one",
  );
  expect(await orders(user)).toEqual([]);
  await user.getByRole("button", { name: "Try again" }).click();
  await expect(user.getByRole("button", { name: "Place order, ₹1,029" })).toBeVisible();
});

test("an order can be cancelled, and becomes the usual only if it is not", async ({ user }) => {
  await addDosa(user);
  await (await cart(user)).getByRole("button", { name: "Review order" }).click();
  await user.getByRole("button", { name: /^Place order/ }).click();
  await user.getByRole("button", { name: "Cancel this order" }).click();
  await expect(user.getByRole("heading", { name: "Cancelled" })).toBeVisible();
  await user.goto("/");
  await expect(user.getByText("See the whole menu").first()).toBeVisible();
  await expect(user.getByText("Your usual from")).toHaveCount(0);

  await addDosa(user);
  await (await cart(user)).getByRole("button", { name: "Review order" }).click();
  await user.getByRole("button", { name: /^Place order/ }).click();
  await expect(user.getByRole("heading", { name: /Order placed/ })).toBeVisible();
  await user.goto("/");
  const usual = user.getByRole("listitem").filter({ hasText: "Your usual from Chaat Hub 1?" });
  await usual.getByRole("button", { name: "Add to cart" }).click();
  await expect((await cart(user)).getByLabel("1 in cart")).toBeVisible();

  await user.goto("/settings");
  await user.getByRole("button", { name: `One more ${DOSA} in your usual` }).click();
  await expect(user.getByText(", changed by you")).toBeVisible();
  await user.getByRole("button", { name: "Forget the usual from Chaat Hub 1" }).click();
  await expect(user.getByText("Nothing yet.")).toBeVisible();
});

test("settings are saved, and an unlisted allergy stops ordering", async ({ user }) => {
  await user.goto("/settings");
  await user.getByRole("combobox", { name: "City" }).first().selectOption("Mumbai");
  await user.getByLabel("Another allergy").fill("sesame");
  await user.getByRole("button", { name: "Save changes" }).click();
  await expect(user.getByText("Saved.")).toBeVisible();
  await user.reload();
  await expect(user.getByRole("combobox", { name: "City" }).first()).toHaveValue("Mumbai");
  await expect(user.getByLabel("Another allergy")).toHaveValue("sesame");
  await expect(user.getByLabel("Peanut")).toBeChecked();
  await user.goto("/");
  await expect(user.getByText("No restaurant has a dish that fits.")).toBeVisible();
  await expect(user.getByRole("button", { name: /^Add / })).toHaveCount(0);

  await user.goto("/settings");
  await user.getByLabel("Name for the address").fill("Work");
  await user.getByLabel("Address", { exact: true }).fill("9 Linking Road");
  await user.getByRole("button", { name: "Add", exact: true }).click();
  await user.getByRole("button", { name: "Use by default" }).click();
  await expect(user.getByText("9 Linking Road, Mumbai")).toBeVisible();
  await user.getByRole("button", { name: "Remove the address Home" }).click();
  await expect(user.getByText("12, 4th Cross")).toHaveCount(0);
});

test("the wheel brings the next suggestion forward and adds it", async ({ user }) => {
  await user.goto("/");
  const wheel = user.getByRole("group", { name: "Suggested dishes" });
  const add = wheel.getByRole("button", { name: /^Add / });
  const first = await add.getAttribute("aria-label");
  await wheel.getByRole("button", { name: "Next suggestion" }).click();
  await expect(add).not.toHaveAttribute("aria-label", String(first));
  await wheel.getByRole("button", { name: "Previous suggestion" }).click();
  await expect(add).toHaveAttribute("aria-label", String(first));
  await add.click();
  await expect(wheel.getByLabel("1 in cart")).toBeVisible();
  await expect(user.getByRole("button", { name: "Cart, 1 item" })).toBeVisible();
});

test("pages are light until dark is chosen, and the choice is kept", async ({ user }) => {
  await user.emulateMedia({ colorScheme: "dark" }); // the system setting does not decide
  await user.goto("/");
  const page = user.locator("html");
  await expect(page).toHaveCSS("background-color", "rgb(255, 244, 230)");
  await user.getByRole("switch", { name: "Dark mode" }).click();
  await expect(page).toHaveCSS("background-color", "rgb(1, 23, 13)");
  await user.goto("/settings");
  await expect(page).toHaveCSS("background-color", "rgb(1, 23, 13)");
  await user.getByRole("switch", { name: "Use the dark colours" }).click();
  await expect(page).toHaveCSS("background-color", "rgb(255, 244, 230)");
  await expect(user.getByRole("switch", { name: "Dark mode" })).not.toBeChecked();
});

for (const theme of ["light", "dark"]) {
  test(`no page has accessibility faults or scrolls sideways in ${theme}`, async ({ user }) => {
    test.setTimeout(90_000);
    await user.addInitScript((t) => localStorage.setItem("twiggy_theme", t), theme);
    // Faults are looked for in the page as it stands once everything has arrived.
    await user.emulateMedia({ reducedMotion: "reduce" });
    await addDosa(user);
    await (await cart(user)).getByRole("button", { name: "Review order" }).click();
    await expect(user.getByRole("button", { name: /^Place order/ })).toBeVisible();
    await faultless(user, "checkout");
    await user.getByRole("button", { name: /^Place order/ }).click();
    await expect(user.getByRole("heading", { name: /Order placed/ })).toBeVisible();
    const order = new URL(user.url()).pathname;
    await addDosa(user);
    const pages = ["/", "/restaurants/R001", "/genie", "/orders", order, "/settings", "/welcome"];
    for (const path of pages) {
      await user.goto(path);
      await expect(user.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(user.getByText(/^Loading/)).toHaveCount(0);
      await faultless(user, path);
      for (const width of [320, 820, 1180]) {
        await user.setViewportSize({ width, height: 900 });
        const extra = await user.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
        );
        expect(extra, `${path} at ${width}`).toBeLessThanOrEqual(0);
      }
    }
  });
}

async function faultless(page: Page, where: string) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  const faults = violations.flatMap((v) =>
    v.nodes.map((n) => `${where} ${v.id}: ${n.html} ${n.failureSummary}`),
  );
  expect(faults).toEqual([]);
}
