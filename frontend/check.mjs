// 本地验收脚本。所有截图均在密码输入前或登录成功后保存。
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";
const settings = Object.fromEntries(
  readFileSync(new URL("../.env", import.meta.url), "utf8")
    .trim()
    .split(/\r?\n/)
    .map((s) => s.split("=")),
);
const browser = await chromium.launch({ channel: "msedge", headless: true });
let errors = [];
async function visit(role) {
  const p = await browser.newPage({
    viewport: { width: 1440, height: 940 },
    deviceScaleFactor: 1,
  });
  p.on("pageerror", (e) => errors.push(e.message));
  p.setDefaultTimeout(18000);
  await p.goto("http://127.0.0.1:8028/");
  await p.getByPlaceholder("请输入账号").waitFor();
  if (role === "maker") await shot(p, "00-login");
  await p.getByPlaceholder("请输入账号").fill(role);
  await p
    .getByPlaceholder("请输入密码")
    .fill(settings["INIT_" + role.toUpperCase()]);
  await p.getByRole("button", { name: "登录" }).click();
  await p.locator("aside").waitFor();
  return p;
}
async function shot(p, name) {
  await p.waitForTimeout(1450);
  await p.screenshot({
    path: "../screenshots/" + name + ".png",
    fullPage: true,
  });
  console.log(name);
}
const go = async (p, text) =>
  p.locator("aside>button").filter({ hasText: text }).click();
try {
  const p = await visit("maker");
  await shot(p, "01-home");
  await go(p, "数据源与资产");
  if (!(await p.getByText("分析库 · logs_day", { exact: true }).count())) {
    await p.getByText("连接数据源", { exact: true }).click();
    await p.getByRole("button", { name: "测试并登记" }).click();
  } else
    await p
      .locator("tr")
      .filter({ hasText: "分析库 · logs_day" })
      .first()
      .click();
  await p.getByText("资产探查", { exact: true }).waitFor();
  await shot(p, "02-profile");
  await p.keyboard.press("Escape");
  await go(p, "管道设计");
  await p.locator(".draft").first().click();
  await p.locator(".dag").waitFor();
  await shot(p, "03-studio");
  await p.getByRole("tab", { name: "HOCON" }).click();
  await shot(p, "04-hocon");
  await go(p, "审批中心");
  await p.locator("tr.selectable").first().click();
  await shot(p, "05-approve");
  await p.keyboard.press("Escape");
  await go(p, "运行中心");
  for (const [asset, name] of [
    ["正常访问日志", "06-publish"],
    ["格式漂移日志", "07-rollback"],
  ]) {
    await p.locator("tr.selectable").filter({ hasText: asset }).first().click();
    await p.locator(".el-drawer canvas").first().waitFor();
    await shot(p, name);
    await p.keyboard.press("Escape");
    await p.waitForTimeout(400);
  }
  await go(p, "项目成员");
  await shot(p, "08-members");
  await p.getByRole("button", { name: "退出登录" }).click();
  await p.getByPlaceholder("请输入账号").waitFor();
  const a = await visit("auditor");
  await go(a, "安全治理");
  await a.getByText("签名有效").first().waitFor();
  await shot(a, "09-benchmark");
  await a.getByRole("button", { name: "退出登录" }).click();
  if (errors.length) throw new Error(errors.join(";"));
} finally {
  await browser.close();
}
