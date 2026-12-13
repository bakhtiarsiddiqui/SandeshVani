import { writeFile } from "node:fs/promises";

// Optional local axe-core bundle. Store selectors, never record text or form values.
export async function audit(page, path) {
  if (!process.env.SV_AXE) return;
  if (!await page.evaluate(() => !!window.axe)) {
    await page.addScriptTag({path: process.env.SV_AXE});
  }
  const findings = await page.evaluate(async () => {
    await Promise.all(document.getAnimations().filter(a => a.effect.getTiming().iterations === 1).map(a => a.finished.catch(() => {})));
    const { violations } = await window.axe.run(document, {
      runOnly: {type:"tag", values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]},
    });
    return violations.map(({id, nodes}) => ({
      id, selectors: nodes.map(n => n.target.join(" ")),
      example: nodes[0].failureSummary,
    }));
  });
  await writeFile(path + ".json", JSON.stringify(findings, null, 2));
}
