import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import {
  addDosa,
  advance,
  cart,
  closeCart,
  DOSA,
  expect,
  goTo,
  kitchenKey,
  orders,
  test,
} from "./helpers";

const checkout = (page: Page) => page.getByRole("dialog", { name: "Check your order" });
const day = (page: Page) => page.getByRole("combobox", { name: "Delivery day" });
const at = (page: Page) => page.getByRole("combobox", { name: "Delivery time", exact: true });

/** Order one dosa for the second day on offer, at 7:30 in the evening. */
async function preorder(page: Page) {
  await addDosa(page);
  await (await cart(page)).getByRole("button", { name: "Review order" }).click();
  await day(page).selectOption({ index: 2 });
  await at(page).selectOption("7:30 pm");
  const schedule = checkout(page).getByRole("button", { name: "Schedule order, ₹343" });
  await expect(schedule).toBeEnabled();
  await expect(checkout(page).getByText(/^Pre-order for .*7:30 pm/)).toBeVisible();
  await schedule.click();
  await expect(page.getByRole("heading", { name: /Pre-order scheduled/ })).toBeVisible();
}

test("schedule an order while open, then change its time and cancel it", async ({ user }) => {
  await preorder(user);
  await expect(user.getByRole("paragraph").filter({ hasText: /^Pre-order$/ })).toBeVisible();
  await user.getByRole("button", { name: "Change delivery time" }).click();
  const dialog = user.getByRole("dialog", { name: "Change delivery time" });
  await expect(at(user)).toHaveValue(/T19:30/);
  await at(user).selectOption("8:15 pm");
  await dialog.getByRole("button", { name: /^Deliver on .*8:15 pm$/ }).click();
  await expect(dialog).toHaveCount(0);
  await expect(user.getByText(/^, arriving on|Scheduled for .*8:15 pm/).first()).toBeVisible();

  await user.goto("/orders");
  await expect(user.getByText(/^Pre-order for .*8:15 pm$/)).toBeVisible();
  await user.getByRole("link", { name: /Chaat Hub 1/ }).click();
  await user.getByRole("button", { name: "Cancel this order" }).click();
  await expect(user.getByRole("heading", { name: "Cancelled" })).toBeVisible();
  await expect(user.getByRole("button", { name: "Change dishes" })).toHaveCount(0);
});

test("change the dishes of a pre-order without placing another", async ({ user }) => {
  await preorder(user);
  await addDosa(user); // something else is in the cart by now
  await user.goto("/orders");
  await user.getByRole("link", { name: /Pre-order for/ }).click();
  await user.getByRole("button", { name: "Change dishes" }).click();
  await user.getByRole("button", { name: "Empty and change" }).click();
  const panel = await cart(user);
  await expect(panel.getByText(/You are changing your pre-order for .*7:30 pm/)).toBeVisible();
  await panel.getByRole("button", { name: `One more ${DOSA}` }).click();
  await panel.getByRole("button", { name: "Review order" }).click();
  await expect(at(user)).toHaveValue(/T19:30/); // the time is kept
  await checkout(user).getByRole("button", { name: "Save changes, ₹686" }).click();
  await expect(user.getByText(`2 × ${DOSA}`)).toBeVisible();
  const mine = await orders(user);
  expect(mine.map((o) => [o.status, o.total])).toEqual([["SCHEDULED", 686]]);
});

test("a closed restaurant takes a pre-order, and cooks it in time @clock", async ({
  user,
  browser,
}) => {
  test.setTimeout(60_000);
  await user.emulateMedia({ reducedMotion: "reduce" });
  await goTo("03:00");
  await user.goto("/");
  await expect(user.getByText("Restaurants are closed now, so order ahead")).toBeVisible();
  await expect(user.getByText("Pre-order for later").first()).toBeVisible();
  await user.goto("/restaurants/R001");
  await expect(user.getByText(/closed right now.*You can still order/)).toBeVisible();
  await user.getByRole("button", { name: `Pre-order ${DOSA}`, exact: true }).click();
  const panel = await cart(user);
  await expect(panel.getByText(/this will be a pre-order/)).toBeVisible();
  await panel.getByRole("button", { name: "Choose delivery time" }).click();
  await expect(at(user)).toBeVisible();
  await expect(day(user).getByRole("option", { name: "As soon as possible" })).toHaveCount(0);
  const offered = await at(user).getByRole("option").allTextContents();
  expect(offered.at(-1)).toBe("10:45 pm"); // open until 11
  expect(offered[0]).toMatch(/^10:[34]|^11:0/); // opens at 10, and the dosa takes a while
  await at(user).selectOption("7:30 pm");
  await faultless(user);
  await checkout(user)
    .getByRole("button", { name: /^Schedule order/ })
    .click();
  await expect(user.getByRole("heading", { name: /Pre-order scheduled/ })).toBeVisible();
  await faultless(user);
  const number = new URL(user.url()).pathname.split("/").at(-1)!.slice(0, 8).toUpperCase();

  // The restaurant sees it waiting, apart from its active orders.
  const kitchen = await (await browser.newContext({ reducedMotion: "reduce" })).newPage();
  await kitchen.goto("/kitchen");
  await kitchen.getByLabel("Restaurant key").fill("ktn_not_a_real_key");
  await kitchen.getByRole("button", { name: "Open the queue" }).click();
  await expect(kitchen.getByText("This restaurant key is not valid.")).toBeVisible();
  await kitchen.getByLabel("Restaurant key").fill(await kitchenKey("R001"));
  await kitchen.getByRole("button", { name: "Open the queue" }).click();
  const active = kitchen.getByRole("region", { name: "Active orders" });
  const waiting = kitchen.getByRole("region", { name: "Scheduled for later" });
  await expect(waiting.getByText(number)).toBeVisible();
  await expect(waiting.getByText(/7:30 pm$/).first()).toBeVisible();
  await expect(active.getByText(number)).toHaveCount(0);
  await faultless(kitchen);
  expect(await kitchen.evaluate(() => document.cookie)).toBe("");

  // Nothing happens until it is nearly time, and then every step does by itself.
  await goTo("18:30");
  await user.reload();
  await expect(user.getByRole("heading", { name: /scheduled/i }).first()).toBeVisible();
  await expect(async () => {
    await advance(2);
    await expect(user.getByRole("heading", { name: "Confirmed" })).toBeVisible({ timeout: 3500 });
  }).toPass({ timeout: 40_000 });
  await kitchen.reload();
  await expect(active.getByText(number)).toBeVisible();
  await expect(waiting.getByText(number)).toHaveCount(0);
  await expect(user.getByRole("button", { name: "Change dishes" })).toHaveCount(0);
  await goTo("19:30");
  await expect(user.getByRole("heading", { name: "Delivered" })).toBeVisible();
  const progress = user.getByRole("region", { name: "Order progress" });
  await expect(progress.getByRole("time")).toHaveCount(5);
  await kitchen.reload();
  await expect(kitchen.getByRole("heading", { name: "Active orders" })).toBeVisible();
  await expect(kitchen.getByText(number)).toHaveCount(0);
  await closeCart(user);
});

async function faultless(page: Page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(violations.flatMap((v) => v.nodes.map((n) => `${v.id}: ${n.html}`))).toEqual([]);
  const extra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(extra).toBeLessThanOrEqual(0);
}
