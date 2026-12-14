import {toHost} from "../shared/url";
import {findTab} from "./chrome-helpers";

export type PageVariable = { name: string; xpath: string };
export type NamingRule = { hosts: string[]; variables: PageVariable[] };

// A slow page must not hold up the download; the desktop falls back when a value is missing.
const READ_TIMEOUT_MS = 500;
const MAX_VALUE_LENGTH = 100;

function isPageVariable(value: unknown): value is PageVariable {
  const variable = value as PageVariable;
  return Boolean(variable) && typeof variable.name === "string" && typeof variable.xpath === "string";
}

export function toNamingRules(raw: unknown): NamingRule[] {
  if (!Array.isArray(raw)) { return []; }
  return raw.flatMap((item) => {
    const rule = item as Partial<NamingRule> | null;
    if (!rule || !Array.isArray(rule.hosts) || !Array.isArray(rule.variables)) { return []; }
    return [{
      hosts: rule.hosts.filter((host): host is string => typeof host === "string"),
      variables: rule.variables.filter(isPageVariable).map(({ name, xpath }) => ({ name, xpath })),
    }];
  });
}

// Mirrors app/naming.py; tests/samples/host_match.json keeps the two in step.
export function matchHost(host: string, patterns: readonly string[]): boolean {
  return patterns.some((pattern) => pattern.startsWith("*.")
    ? host === pattern.slice(2) || host.endsWith(pattern.slice(1))
    : host === pattern);
}

export function matchRule(host: string, rules: readonly NamingRule[]): NamingRule | null {
  return rules.find((rule) => matchHost(host, rule.hosts)) ?? null;
}

// Runs inside the page: executeScript serializes it, so it may use nothing from this module.
function readXPathTexts(xpaths: string[], maxLength: number): string[] {
  const toText = (value: unknown) => Array.from(String(value ?? "").replace(/\s+/g, " ").trim()).slice(0, maxLength).join("");
  return xpaths.map((xpath) => {
    try {
      const result = document.evaluate(xpath, document, null, XPathResult.ANY_TYPE, null);
      switch (result.resultType) {
        case XPathResult.STRING_TYPE:
          return toText(result.stringValue);
        case XPathResult.NUMBER_TYPE:
          return Number.isNaN(result.numberValue) ? "" : toText(result.numberValue);
        case XPathResult.BOOLEAN_TYPE:
          return toText(result.booleanValue);
      }
      // ANY_TYPE leaves node order unspecified; the first value must be the first in the document
      const nodes = document.evaluate(xpath, document, null, XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null);
      for (let i = 0; i < nodes.snapshotLength; i += 1) {
        const text = toText(nodes.snapshotItem(i)?.textContent);
        if (text) { return text; }
      }
    } catch { /* invalid XPath or the page changed while reading */ }
    return "";
  });
}

// Reads from the tab only while it still shows the Source Page's host, so a tab that has
// moved on to another site never lends its values.
export async function readPageVariables(
  tabId: number | null,
  pageUrl: string,
  rules: readonly NamingRule[],
): Promise<Record<string, string>> {
  const host = toHost(pageUrl);
  const variables = matchRule(host, rules)?.variables ?? [];
  if (tabId == null || variables.length === 0 || toHost((await findTab(tabId))?.url ?? "") !== host) {
    return {};
  }

  let timeoutId: ReturnType<typeof setTimeout> | undefined;
  const texts = await Promise.race([
    chrome.scripting.executeScript({
      target: { tabId },
      func: readXPathTexts,
      args: [variables.map((variable) => variable.xpath), MAX_VALUE_LENGTH],
      injectImmediately: true,
    }).then((results) => results[0]?.result ?? [], () => []),
    new Promise<string[]>((resolve) => {
      timeoutId = setTimeout(() => resolve([]), READ_TIMEOUT_MS);
    }),
  ]);
  clearTimeout(timeoutId);

  const values: Record<string, string> = {};
  variables.forEach((variable, index) => {
    const text = texts[index];
    if (typeof text === "string" && text) { values[variable.name] = text; }
  });
  return values;
}
