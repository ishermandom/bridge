// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Plays whole hands in a headless browser against a running site, clicking
// the first legal card at every turn, and reports how long the robots took
// and any errors the page logged. A screenshot of the last finished hand is
// saved for a look at the layout.
//
// Usage: node scripts/smoke.mjs <site URL> <hand count> <screenshot path>
//
// The browser is the newest headless Chromium under PLAYWRIGHT_BROWSERS_PATH,
// whatever revision playwright-core would ask for: machines that share one
// browser directory often hold different revisions than any one install wants.

import { readdirSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "playwright-core";

function newestHeadlessChromium() {
  const browsersPath = process.env.PLAYWRIGHT_BROWSERS_PATH;
  if (!browsersPath) {
    return undefined;
  }
  const newest = readdirSync(browsersPath)
    .filter((name) => name.startsWith("chromium_headless_shell-"))
    .sort((a, b) => Number(b.split("-")[1]) - Number(a.split("-")[1]))[0];
  return newest === undefined
    ? undefined
    : join(
        browsersPath,
        newest,
        "chrome-headless-shell-mac-arm64",
        "chrome-headless-shell",
      );
}

const [siteUrl, handCountText, screenshotPath] = process.argv.slice(2);
if (!siteUrl || !handCountText || !screenshotPath) {
  console.error("usage: node scripts/smoke.mjs <url> <hands> <screenshot>");
  process.exit(2);
}
const handCount = Number(handCountText);

const browser = await chromium.launch({
  executablePath: newestHeadlessChromium(),
});
const page = await browser.newPage({
  viewport: { width: 1360, height: 900 },
  colorScheme: "dark",
});
const pageErrors = [];
page.on("pageerror", (error) => pageErrors.push(String(error)));
page.on("console", (message) => {
  if (message.type() === "error") {
    pageErrors.push(message.text());
  }
});

const startedAt = Date.now();
await page.goto(siteUrl);
await page.waitForSelector(".contract-name", { timeout: 60000 });
console.log(`first board ready after ${Date.now() - startedAt} ms`);

for (let hand = 1; hand <= handCount; hand++) {
  const contract = await page.textContent(".contract-name");
  const auction = await page.$$eval(".auction td", (cells) =>
    cells
      .map((cell) => cell.textContent)
      .filter(Boolean)
      .join(" "),
  );
  let playerCards = 0;
  let robotWaitMs = 0;
  let longestRobotWaitMs = 0;
  for (;;) {
    if (await page.$(".result")) {
      break;
    }
    if (await page.$(".error")) {
      throw new Error(
        `page showed an error: ${await page.textContent(".error")}`,
      );
    }
    const playable = await page.$(".card.playable");
    if (playable) {
      if (hand === handCount && playerCards === 8) {
        await page.screenshot({
          path: screenshotPath.replace(/\.png$/, "-midplay.png"),
        });
      }
      // The next card in the hand covers all but a strip of this one, so
      // click inside that strip.
      await playable.click({ position: { x: 8, y: 30 } });
      playerCards++;
      continue;
    }
    // A robot's turn: time how long until the player can act again.
    const waitStart = Date.now();
    await page.waitForSelector(".card.playable, .result, .error", {
      timeout: 60000,
    });
    const waited = Date.now() - waitStart;
    if (playerCards === 0) {
      console.log(`hand ${hand}: opening lead took ${waited} ms`);
    }
    robotWaitMs += waited;
    longestRobotWaitMs = Math.max(longestRobotWaitMs, waited);
  }
  await page.waitForSelector(".review .dd-table", { timeout: 60000 });
  const result = await page.textContent(".result");
  console.log(
    `hand ${hand}: ${contract} | ${auction} | ${result} | ` +
      `player cards ${playerCards}, robot waits ${robotWaitMs} ms total, ` +
      `longest ${longestRobotWaitMs} ms`,
  );
  if (hand === handCount) {
    await page.screenshot({ path: screenshotPath, fullPage: true });
  } else {
    await page.click("button.primary");
    await page.waitForSelector(".contract-name", { timeout: 60000 });
  }
}

await browser.close();
console.log(
  pageErrors.length === 0
    ? "no page errors"
    : `page errors:\n${pageErrors.join("\n")}`,
);
