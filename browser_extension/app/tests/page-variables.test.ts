import assert from "node:assert/strict";
import test, {type TestContext} from "node:test";

import {matchHost, type NamingRule, readPageVariables} from "../src/background/page-variables";
import hostSamples from "../../../tests/samples/host_match.json";

const WATCH_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ";
const CHANNEL_XPATH = "//ytd-video-owner-renderer//*[@id='channel-name']//a/text()";
const YOUTUBE_RULES: NamingRule[] = [{
  hosts: ["*.youtube.com"],
  variables: [{ name: "username", xpath: CHANNEL_XPATH }, { name: "views", xpath: "//*[@id='views']" }],
}];

type FakePage = {
  tabUrls: Map<number, string>;
  injections: Array<{ tabId: number; xpaths: string[] }>;
};

// The XPath itself runs in the browser; here each tab answers with the texts its page would yield.
function installChrome(t: TestContext, answer: (xpaths: string[]) => Promise<string[]>): FakePage {
  const globals = globalThis as Record<string, unknown>;
  const previous = globals.chrome;
  const page: FakePage = { tabUrls: new Map([[7, WATCH_URL]]), injections: [] };
  globals.chrome = {
    tabs: {
      get: async (tabId: number) => {
        const url = page.tabUrls.get(tabId);
        if (url === undefined) { throw new Error(`No tab with id: ${tabId}`); }
        return { id: tabId, url };
      },
    },
    scripting: {
      executeScript: async (injection: { target: { tabId: number }; args: [string[], number] }) => {
        const [xpaths] = injection.args;
        page.injections.push({ tabId: injection.target.tabId, xpaths });
        return [{ frameId: 0, result: await answer(xpaths) }];
      },
    },
  };
  t.after(() => { globals.chrome = previous; });
  return page;
}

async function flushMicrotasks(rounds = 8): Promise<void> {
  for (let i = 0; i < rounds; i += 1) {
    await Promise.resolve();
  }
}

test("match_host_agrees_with_desktop_samples", () => {
  for (const sample of hostSamples) {
    assert.equal(matchHost(sample.host, sample.patterns), sample.isMatch, JSON.stringify(sample));
  }
});

test("read_page_variables_returns_texts_by_variable_name_and_skips_blank_ones", async (t) => {
  const page = installChrome(t, async () => ["Rick Astley", ""]);

  assert.deepEqual(await readPageVariables(7, WATCH_URL, YOUTUBE_RULES), { username: "Rick Astley" });
  assert.deepEqual(page.injections, [{ tabId: 7, xpaths: [CHANNEL_XPATH, "//*[@id='views']"] }]);
});

test("read_page_variables_leaves_pages_without_matching_rule_untouched", async (t) => {
  const page = installChrome(t, async () => ["Rick Astley", "1"]);
  page.tabUrls.set(8, "https://example.com/post");

  assert.deepEqual(await readPageVariables(8, "https://example.com/post", YOUTUBE_RULES), {});
  assert.deepEqual(await readPageVariables(7, WATCH_URL, []), {});
  assert.deepEqual(page.injections, []);
});

test("read_page_variables_skips_tab_that_left_source_page_host", async (t) => {
  const page = installChrome(t, async () => ["Someone Else", "1"]);
  page.tabUrls.set(7, "https://music.youtube.com/watch?v=dQw4w9WgXcQ");

  assert.deepEqual(await readPageVariables(7, WATCH_URL, YOUTUBE_RULES), {});
  assert.deepEqual(await readPageVariables(null, WATCH_URL, YOUTUBE_RULES), {});
  assert.deepEqual(page.injections, []);
});

test("read_page_variables_gives_up_on_unresponsive_page", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  t.after(() => t.mock.timers.reset());
  installChrome(t, () => new Promise<string[]>(() => {}));

  const pending = readPageVariables(7, WATCH_URL, YOUTUBE_RULES);
  await flushMicrotasks();
  t.mock.timers.tick(500);

  assert.deepEqual(await pending, {});
});
