import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, test } from "node:test";
import { chromium } from "playwright-core";

const origin = process.env.ETL_TEST_URL || "http://127.0.0.1:8028";
const password = readFileSync(new URL("../.env", import.meta.url), "utf8")
  .match(/^INIT_MAKER=(.+)$/m)?.[1]
  .trim();
let browser;

before(async () => {
  assert.ok(password, "Local maker account is required");
  browser = await chromium.launch({ channel: "msedge", headless: true });
});
after(async () => browser?.close());

async function usePage(run, options = {}) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 940 }, ...options });
  page.setDefaultTimeout(6000);
  try {
    await run(page);
  } finally {
    await page.close();
  }
}

const status = (page, text) => page.getByRole("status").filter({ hasText: text });
const signIn = async (page) => {
  await page.goto(origin);
  await page.getByPlaceholder("请输入账号").fill("maker");
  await page.getByPlaceholder("请输入密码").fill(password);
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await page.getByRole("heading", { name: "总览工作台" }).waitFor();
};
const navigate = (page, name) => page.locator("aside").getByRole("button", { name }).click();

test("shows a startup indicator while the initial session request is pending", () =>
  usePage(async (page) => {
    const gate = Promise.withResolvers();
    await page.route("**/api/me", async (route) => {
      await gate.promise;
      await route.continue();
    });
    try {
      await page.goto(origin);
      await status(page, "正在检查登录状态").waitFor({ timeout: 1500 });
      assert.equal(await page.getByPlaceholder("请输入账号").count(), 0);
    } finally {
      gate.resolve();
    }
    await page.getByPlaceholder("请输入账号").waitFor();
    await status(page, "正在检查登录状态").waitFor({ state: "hidden" });
  }));

test("dashboard load errors allow retry without signing in again", () =>
  usePage(async (page) => {
    await page.route("**/api/dashboard", (route) =>
      route.fulfill({ status: 503, json: { detail: "项目数据暂不可用" } }),
    { times: 1 });
    await page.goto(origin);
    await page.getByPlaceholder("请输入账号").fill("maker");
    await page.getByPlaceholder("请输入密码").fill(password);
    await page.getByRole("button", { name: "登录", exact: true }).click();
    await page.getByRole("alert").filter({ hasText: "项目数据暂不可用" }).waitFor({ timeout: 2000 });
    await page.getByRole("button", { name: "重试" }).click();
    await page.getByRole("heading", { name: "总览工作台" }).waitFor();
  }));

test("navigation animates the incoming view and respects reduced motion", async () => {
  for (const reducedMotion of ["no-preference", "reduce"]) {
    await usePage(async (page) => {
      await signIn(page);
      await page.evaluate(() => {
        window.viewAnimations = 0;
        document.addEventListener("animationstart", (event) => {
          if (event.target.matches("main .content")) window.viewAnimations++;
        });
      });
      await navigate(page, "运行中心");
      await page.getByRole("heading", { name: "运行中心", exact: true }).waitFor();
      await page.locator("main .content").evaluate((element) =>
        Promise.all(element.getAnimations().map((animation) => animation.finished)),
      );
      assert.equal(await page.evaluate(() => window.viewAnimations), reducedMotion === "reduce" ? 0 : 1);
      assert.equal(await page.locator("aside [aria-current=page]").innerText(), "运行中心");
    }, reducedMotion === "reduce"
      ? { reducedMotion, viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }
      : { reducedMotion });
  }
});

test("opening a run shows progress until its data arrives", () =>
  usePage(async (page) => {
    await signIn(page);
    const gate = Promise.withResolvers();
    await page.route("**/api/runs/*", async (route) => {
      await gate.promise;
      await route.continue();
    }, { times: 1 });
    await navigate(page, "运行中心");
    try {
      await page.locator("main tr.selectable").first().click();
      await status(page, "正在加载运行详情").waitFor({ timeout: 1500 });
    } finally {
      gate.resolve();
    }
    await page.getByText("执行监控与质量报告", { exact: true }).waitFor();
    await status(page, "正在加载运行详情").waitFor({ state: "hidden" });
  }));
