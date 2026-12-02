"use strict";
const assert = require("node:assert/strict");
const { readFile, writeFile } = require("node:fs/promises");
const { pathToFileURL } = require("node:url");
const { chromium } = require(process.env.FORKPOINT_PLAYWRIGHT || "playwright");

async function main() {
    const [file, altered] = process.argv.slice(2);
    const html = await readFile(file, "utf8");
    const marker = 'id="recording">';
    const start = html.indexOf(marker) + marker.length;
    assert.equal(html[start], "{");
    await writeFile(altered, html.slice(0, start) + " " + html.slice(start));
    const browser = await chromium.launch({ executablePath: process.env.FORKPOINT_CHROME });
    try {
        const page = await browser.newPage({ offline: true, viewport: { width: 390, height: 844 } });
        const requests = [];
        const errors = [];
        page.on("request", (request) => { if (/^https?:/.test(request.url())) requests.push(request.url()); });
        page.on("pageerror", (error) => errors.push(error.message));
        await page.goto(pathToFileURL(file).href);
        await page.locator("#policy option").first().waitFor({ state: "attached" });
        const hybrid = await page.locator("#policy option").allTextContents();
        assert.ok(hybrid.length > 1);
        const name = hybrid.find(value => /^H5 .*4 question/.test(value)) ||
            hybrid.find(value => /^H5\b/.test(value));
        if (name) {
            await page.getByLabel("Policy").selectOption({ label: name });
            const decision = page.getByText("Strategy decision", { exact: true });
            if (await decision.count()) {
                await decision.click();
                assert.ok(await page.locator("#detail details[open] pre").isVisible());
            }
        }
        const budget = hybrid.find(value => /^B6 .*4 question/.test(value));
        if (process.env.FORKPOINT_REQUIRE_BUDGET) assert.ok(budget);
        if (budget) {
            await page.getByLabel("Policy").selectOption({ label: budget });
            const budgetPanel = page.getByText("Evidence budget", { exact: true });
            let inspected = false;
            for (const option of await page.locator("#scenario option").allTextContents()) {
                await page.getByLabel("Scenario").selectOption({ label: option });
                if (await budgetPanel.count()) {
                    await page.locator("#timeline button").first().focus();
                    await page.keyboard.press("Enter");
                    assert.match(await page.locator("#detail").innerText(), /remaining before this decision/);
                    inspected = true;
                    break;
                }
            }
            assert.ok(inspected);
        }
        const demo = hybrid.find(value => value.startsWith("H5 causal replay"));
        if (demo) {
            await page.getByLabel("Policy").selectOption({ label: demo });
            await page.locator("#timeline button").nth(1).click();
            assert.match(await page.locator("#detail").innerText(), /Assessment: verified/);
            assert.match(await page.locator("#detail").innerText(), /Causal explanation\s+contradicted/);
        }
        const selectors = page.locator("#frontier details summary");
        if (await selectors.count()) {
            await selectors.first().click();
            const event = page.locator("#frontier details[open] td button").first();
            if (await event.count()) {
                await event.click();
                assert.match(await page.locator("#frontier details[open]").innerText(), /Recorded oracle: validated/);
            }
        }
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        await page.goto(pathToFileURL(altered).href);
        await page.getByRole("alert").waitFor();
        assert.match(await page.getByRole("alert").innerText(), /integrity check/);
        assert.equal(await page.locator("#timeline button").count(), 0);
        assert.deepEqual(requests, []);
        assert.deepEqual(errors, []);
        console.log(JSON.stringify({ offline: true, rejectedAlteration: true, noPageErrors: true, responsive: true }));
    } finally {
        await browser.close();
    }
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
