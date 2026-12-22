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
export const wide = (page: Page) => (page.viewportSize()?.width ?? 0) >= 1024;

/** The cart: beside the page on a desktop, in a sheet on a phone. */
export async function cart(page: Page) {
  if (wide(page)) return page.getByRole("complementary", { name: "Your cart" });
  const sheet = page.getByRole("dialog", { name: "Your cart" });
  if (!(await sheet.isVisible())) await page.getByRole("button", { name: /^Cart/ }).click();
  return sheet;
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

export const advance = (minutes: number) =>
  fetch(`http://127.0.0.1:8128/${minutes}`, { method: "POST" });
