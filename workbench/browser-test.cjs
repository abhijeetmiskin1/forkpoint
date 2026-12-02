"use strict";
const assert = require("node:assert/strict");
const { pathToFileURL } = require("node:url");
const { chromium } = require(process.env.FORKPOINT_PLAYWRIGHT || "playwright");

async function main() {
    const [file, hostile] = process.argv.slice(2);
    const browser = await chromium.launch({ executablePath: process.env.FORKPOINT_CHROME });
    try {
        const context = await browser.newContext({ offline: true });
        const page = await context.newPage();
        const errors = [];
        const network = [];
        page.on("pageerror", (error) => errors.push(error.message));
        page.on("request", (request) => { if (/^https?:/.test(request.url())) network.push(request.url()); });
        await page.goto(pathToFileURL(file).href);
        await page.getByLabel("Scenario").selectOption("equipment_service / specific initial-guard misconception");
        assert.match(await page.locator("#summary").innerText(), /5\/5/);
        await page.locator("#timeline button").nth(2).click();
        assert.match(await page.locator("#detail").innerText(), /checkout.*return/s);
        assert.match(await page.locator("#detail").innerText(), /quarantine/);
        assert.match(await page.locator("#detail").innerText(), /assign_equipment\.py/);
        await page.locator("#frontier summary").first().click();
        assert.ok(await page.locator("#frontier details[open] table").isVisible());
        await page.getByLabel("Policy").selectOption({ label: "Directive 03" });
        assert.match(await page.locator("#summary").innerText(), /2\/5/);
        assert.equal(await page.getByLabel("Scenario").inputValue(), "equipment_service / specific initial-guard misconception");
        await page.getByLabel("Policy").selectOption({ label: "Fixed opener" });
        assert.match(await page.locator("#summary").innerText(), /17 concept observations \/ 55 actual questions/);
        await page.setViewportSize({ width: 390, height: 844 });
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        if (process.env.FORKPOINT_SCREENSHOT) await page.screenshot({ path: process.env.FORKPOINT_SCREENSHOT, fullPage: true });
        if (hostile) {
            await page.goto(pathToFileURL(hostile).href);
            assert.match(await page.locator("#detail").innerText(), /<\/script>/);
            assert.equal(await page.evaluate(() => globalThis.injected), undefined);
        }
        assert.deepEqual(errors, []);
        assert.deepEqual(network, []);
        console.log(JSON.stringify({offline: true, mobile: true, policy_switch: true, turn_evidence: true,
            frontier_matrix: true, no_network: true, hostile_artifact: Boolean(hostile)}));
    } finally {
        await browser.close();
    }
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
