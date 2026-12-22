import { expect, type Page, test as base } from "@playwright/test";

export const PASSWORD = "a long enough password";

/** Each test gets its own signed-in vegetarian in Bengaluru who avoids peanuts. */
export const test = base.extend<{ user: Page }>({
  user: async ({ page, baseURL }, provide, info) => {
    const problems: string[] = [];
    page.on("pageerror", (error) => problems.push(error.message));
    const email = `${info.testId}-${info.retry}-${Date.now()}@example.com`;
    const response = await page.request.post("/api/auth/register", {
      headers: { origin: String(baseURL) },
      data: {
        email,
        password: PASSWORD,
        name: "Asha Rao",
        city: "Bengaluru",
        diet: "veg",
        allergens: ["peanut"],
        address: { line1: "12, 4th Cross, Indiranagar", city: "Bengaluru" },
      },
    });
    expect(response.status(), await response.text()).toBe(201);
    await provide(page);
    expect(problems).toEqual([]);
  },
});
export { expect };

export const DOSA = "Mysore Masala Dosa";

/** The cart opens over the page, from the toolbar. */
export async function cart(page: Page) {
  const sheet = page.getByRole("dialog", { name: "Your cart" });
  if (!(await sheet.isVisible())) await page.getByRole("button", { name: /^Cart/ }).click();
  return sheet;
}

export async function closeCart(page: Page) {
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: "Your cart" })).toHaveCount(0);
}

export async function addDosa(page: Page) {
  await page.goto("/restaurants/R001");
  await page.getByRole("button", { name: `Add ${DOSA}`, exact: true }).click();
  const more = page.getByRole("main").getByRole("button", { name: `One more ${DOSA}` });
  await expect(more).toBeVisible();
}

export async function say(page: Page, text: string) {
  const box = page.getByLabel("Message to Genie");
  await box.fill(text);
  await expect(page.getByRole("button", { name: "Send" })).toBeEnabled(); // not still answering
  await box.press("Enter");
}

export const orders = async (page: Page) =>
  (await (await page.request.get("/api/orders")).json()) as { status: string; total: number }[];

/** Move the server's clock to the next time that it is, say, 03:00 in India. */
export const goTo = (clock: string) =>
  fetch(`http://127.0.0.1:8128/at/${clock}`, { method: "POST" });

export const kitchenKey = async (restaurant: string) =>
  (await fetch(`http://127.0.0.1:8128/key/${restaurant}`, { method: "POST" })).text();

export const advance = (minutes: number) =>
  fetch(`http://127.0.0.1:8128/${minutes}`, { method: "POST" });
