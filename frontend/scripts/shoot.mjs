import puppeteer from "puppeteer-core";

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

async function clickByText(page, text) {
  const handles = await page.$$("button, a");
  for (const h of handles) {
    const t = (await page.evaluate((el) => el.textContent, h)) || "";
    if (t.includes(text)) {
      await h.click();
      return true;
    }
  }
  throw new Error(`no clickable element with text "${text}"`);
}

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: "new",
  args: ["--no-sandbox", "--disable-gpu", "--hide-scrollbars"],
});
const page = await browser.newPage();
await page.setViewport({ width: 1600, height: 1040, deviceScaleFactor: 1 });
await page.goto("http://localhost:3000", { waitUntil: "networkidle2" });

await clickByText(page, "bundled sample");
await new Promise((r) => setTimeout(r, 300));
await clickByText(page, "Generate Discharge Summary");

// wait until the result renders (Section 1 hero appears)
try {
  await page.waitForFunction(() => document.body.innerText.includes("Clinical Summary"), { timeout: 150000 });
} catch {
  console.log("(timed out waiting for result; screenshotting current state)");
}
await new Promise((r) => setTimeout(r, 1500));

// drawer auto-opens on generate -> capture the trace view first (viewport)
await page.screenshot({ path: "ehr_with_trace.png" });

// close drawer (Esc) and capture the full summary
await page.keyboard.press("Escape");
await new Promise((r) => setTimeout(r, 500));
await page.screenshot({ path: "ehr_summary.png", fullPage: true });

await browser.close();
console.log("screenshots: ehr_with_trace.png, ehr_summary.png");
