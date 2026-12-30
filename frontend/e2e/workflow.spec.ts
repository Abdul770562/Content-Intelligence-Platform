import { expect, type Page, test } from "@playwright/test";

const REPORT =
  "The market had 40 stalls. The weather was dry and many visitors came. The market closed at six.";

async function addText(page: Page, title: string, text: string, owner: "I did" | "Someone else") {
  await page.getByRole("button", { name: "Paste text" }).click();
  await page.getByLabel("Title").fill(title);
  await page.getByLabel("Text", { exact: true }).fill(text);
  await page.getByRole("radio", { name: owner }).check();
  await page.getByRole("button", { name: "Add source" }).click();
  await expect(page.getByText(`Added “${title}”.`)).toBeVisible();
}

async function start(page: Page, objective: string, limits?: [string, string]) {
  await page.goto("/#/new");
  await expect(sourceBoxes(page)).toHaveCount(2);
  for (const box of await sourceBoxes(page).all()) await box.check();
  await page.getByLabel("What should the post say").fill(objective);
  if (limits) {
    await page.getByLabel("From").fill(limits[0]);
    await page.getByLabel("to", { exact: true }).fill(limits[1]);
  }
  await page.getByRole("button", { name: "Write the draft" }).click();
  await expect(page.getByRole("heading", { name: objective })).toBeVisible();
}

const sourceBoxes = (page: Page) =>
  page.getByRole("region", { name: "Sources" }).getByRole("checkbox");
const row = (page: Page, text: string) =>
  page.getByRole("list", { name: "Sentences" }).getByRole("listitem").filter({ hasText: text });
const flags = (page: Page) => page.getByRole("region", { name: "Flags to review" });
const evidence = (page: Page) => page.getByRole("complementary", { name: "Evidence" });

test.describe.configure({ mode: "serial" });

test("sources are added by text and by file", async ({ page }) => {
  await page.goto("/#/new");
  await expect(page.getByText("Nothing here yet")).toBeVisible();
  await expect(page.getByRole("button", { name: "Write the draft" })).toBeDisabled();
  await addText(page, "Market diary", REPORT, "I did");

  await page.getByRole("button", { name: "Upload files" }).click();
  await page.locator("input[type=file]").setInputFiles([
    { name: "notice.txt", mimeType: "text/plain", buffer: Buffer.from("The market closed at four.") },
    { name: "photo.png", mimeType: "image/png", buffer: Buffer.from("x") },
  ]);
  await page.getByRole("radio", { name: "Someone else" }).check();
  await page.getByRole("button", { name: "Add source" }).click();
  await expect(page.getByText("Added “notice”.")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("photo.png wasn't added.");
  await expect(sourceBoxes(page)).toHaveCount(2);
});

test("each kind of result is shown with its evidence", async ({ page }) => {
  await start(page, "Tell people about the market", ["5", "400"]);
  await expect(page.getByText("Some sentences need your review")).toBeVisible();

  const expected = [
    ["40 stalls", "Supported"],
    ["street safer", "Please review: No support found"],
    ["Rain kept", "Please review: A source says otherwise"],
    ["closed at six", "Please review: A source says otherwise"],
    ["baked the bread", "Please review: Needs your confirmation"],
    ["worth a visit", "Opinion, not checked"],
  ] as const;
  for (const [text, label] of expected) await expect(row(page, text)).toContainText(label);
  await expect(page.getByText("Not ready yet")).toBeVisible();
  await expect(page.getByText("4 sentences need your review")).toBeVisible();

  await row(page, "closed at six").getByRole("button").click();
  await expect(evidence(page)).toContainText("Says something close");
  await expect(evidence(page)).toContainText("May say otherwise");
  await expect(evidence(page)).toContainText("The market closed at four.");
  await evidence(page).getByText("Show it in the source").first().click();
  await expect(evidence(page).getByRole("region", { name: "Text of Market diary" })).toContainText(
    "The market had 40 stalls.",
  );
  await expect(evidence(page).getByRole("button", { name: /confirm/ })).toHaveCount(0);

  await page.getByText("How the agent worked").click();
  await expect(page.getByText("Wrote a draft of 6 sentences; 4 flagged by the checker")).toBeVisible();
  await expect(page.getByText("Tried finish. Not finished: the checker flagged")).toBeVisible();
});

test("the agent has flagged sentences repaired before it finishes", async ({ page }) => {
  await start(page, "A repaired objective", ["5", "400"]);
  await expect(page.getByText("The draft is finished.")).toBeVisible();
  await expect(page.getByText("Ready for your final read")).toBeVisible();
  await expect(row(page, "There were 40 stalls at the market.")).toContainText("Supported");
  await expect(row(page, "street safer")).toHaveCount(0);
  await page.getByText("How the agent worked").click();
  await expect(page.getByText("Repaired a draft of 3 sentences; nothing flagged")).toBeVisible();
});

test("the author settles every flag and copies the post", async ({ page }) => {
  await start(page, "Tell people about the market again", ["5", "400"]);
  await expect(page.getByText("Not ready yet")).toBeVisible();

  // Copying an unfinished draft asks first.
  await page.getByRole("button", { name: "Copy post" }).click();
  await expect(page.getByText("This draft isn't ready")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();

  // Confirm
  await row(page, "baked the bread").getByRole("button").click();
  await evidence(page).getByRole("button", { name: "It's true, I confirm it" }).click();
  await expect(row(page, "baked the bread")).toContainText("Confirmed by you");
  await expect(flags(page)).not.toContainText("baked the bread");

  // Reject, which keeps the sentence open
  await row(page, "Rain kept").getByRole("button").click();
  await evidence(page).getByRole("button", { name: "Reject" }).click();
  await expect(row(page, "Rain kept")).toContainText("You rejected this");
  await expect(page.getByText("3 sentences need your review")).toBeVisible();

  // Delete, undo, delete again
  await evidence(page).getByRole("button", { name: "Delete" }).click();
  await expect(row(page, "Rain kept")).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(row(page, "Rain kept")).toContainText("A source says otherwise");
  await row(page, "Rain kept").getByRole("button").click();
  await evidence(page).getByRole("button", { name: "Delete" }).click();
  await expect(row(page, "Rain kept")).toHaveCount(0);

  // Edit, which is checked again
  await row(page, "street safer").getByRole("button").click();
  await evidence(page).getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Edit the sentence").fill("There were 40 stalls at the market.");
  await page.getByRole("button", { name: "Save and check" }).click();
  await expect(row(page, "There were 40 stalls at the market.")).toContainText("Checking");
  await expect(row(page, "There were 40 stalls at the market.")).toContainText("Supported");

  await row(page, "closed at six").getByRole("button").click();
  await evidence(page).getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("Ready for your final read")).toBeVisible();
  await page.getByRole("button", { name: "Copy post" }).click();
  await expect(page.getByText("Copied.")).toBeVisible();
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied.replaceAll("\r\n", "\n")).toBe(
    "The market had 40 stalls. There were 40 stalls at the market.\n\nI baked the bread myself. Markets like this are worth a visit.",
  );

  // A reload brings everything back.
  await page.reload();
  await expect(page.getByText("Ready for your final read")).toBeVisible();
  await expect(row(page, "baked the bread")).toContainText("Confirmed by you");
});

test("flags are ranked by level, filtered, and confirmations kept apart", async ({ page }) => {
  await start(page, "Tell people about the market by level", ["5", "400"]);
  await expect(page.getByText("Some sentences need your review")).toBeVisible();
  // A wording rule after full support is only a quick check (D-039).
  await page.getByRole("button", { name: "Add a sentence" }).click();
  await page.getByLabel("New sentence").fill("The market had 40 stalls, and three of them sold bread.");
  await page.getByRole("button", { name: "Save and check" }).click();
  await expect(row(page, "three of them")).toContainText(
    "Please review: Worded differently — quick check",
  );
  await expect(row(page, "street safer")).toContainText("Please review: No support found");

  // Most urgent first; within a level, in the order of the draft.
  const listed = flags(page).getByRole("list", { name: "Flags" }).getByRole("listitem");
  await expect(listed).toHaveText([
    /A source says otherwise: Rain kept/,
    /A source says otherwise: The market closed at six/,
    /No support found: The market made the street safer/,
    /Worded differently — quick check: The market had 40 stalls, and three of them/,
  ]);
  const personal = flags(page).getByRole("list", { name: "Confirmations" }).getByRole("listitem");
  await expect(personal).toHaveText([/Needs your confirmation: I baked the bread myself/]);
  await expect(flags(page).getByRole("button", { name: "All (5)" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );

  await flags(page).getByRole("button", { name: /Critical \(2\)/ }).click();
  await expect(listed).toHaveCount(2);
  await expect(personal).toHaveCount(0);
  await flags(page).getByRole("button", { name: /Review \(1\)/ }).click();
  await expect(listed).toHaveText([/three of them sold bread/]);
  await flags(page).getByRole("button", { name: /Needs your confirmation \(1\)/ }).click();
  await expect(listed).toHaveCount(0);
  await expect(personal).toHaveCount(1);

  // A flag opens its sentence with the API's words and the usual actions.
  await flags(page).getByRole("button", { name: /All/ }).click();
  await flags(page).getByRole("button", { name: /The market closed at six/ }).click();
  await expect(evidence(page).getByRole("heading", { level: 3 })).toHaveText(
    /Please review: A source says otherwise/,
  );
  await expect(evidence(page)).toContainText("One passage backs this up");
  await expect(evidence(page).getByRole("button", { name: "Reject" })).toBeVisible();
  await flags(page).getByRole("button", { name: /three of them/ }).click();
  await expect(evidence(page)).toContainText("one phrase says it differently");
  await expect(evidence(page)).toContainText('The source doesn\'t make this link: "three of them"');
});

test("length and a failed check keep the draft from being ready", async ({ page }) => {
  await start(page, "Tell people about the market at length", ["200", ""]);
  await expect(page.getByText(/words too short/).first()).toBeVisible();
  await page.getByRole("button", { name: "Add a sentence" }).click();
  await page.getByLabel("New sentence").fill("This one is UNCHECKABLE for now.");
  await page.getByRole("button", { name: "Save and check" }).click();
  await expect(row(page, "UNCHECKABLE")).toContainText("Please review: Couldn't be checked");
  await expect(page.getByText("some sentences couldn't be checked")).toBeVisible();
  await page.getByRole("button", { name: "Check again" }).click();
  await expect(row(page, "UNCHECKABLE")).toContainText("Checking");
  await expect(row(page, "UNCHECKABLE")).toContainText("Couldn't be checked");
});

test("a run can be followed and stopped", async ({ page }) => {
  await start(page, "A slow objective");
  await expect(page.getByText(/Searched for “market 0”/)).toBeVisible();
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(page.getByText("Stopping after the current step…")).toBeVisible();
  await expect(page.getByText("You stopped this run.")).toBeVisible();
});

test("missing evidence and a failed model are reported plainly", async ({ page }) => {
  await start(page, "An impossible objective");
  await expect(page.getByText("Your sources don't say enough")).toBeVisible();
  await expect(page.getByText("What did a stall cost?", { exact: true })).toBeVisible();
  await start(page, "A broken objective");
  await expect(page.getByText("The run failed.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Draft" })).toHaveCount(0);
});

test("problems with the server and the model are explained", async ({ page }) => {
  await page.route("**/health", (route) =>
    route.fulfill({ json: { ok: false, model: "The local model isn't running." } }),
  );
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("The local model isn't running.");
  await page.unroute("**/health");

  await page.goto("/#/runs/999");
  await expect(page.getByText("This draft isn't here")).toBeVisible();

  await page.route("**/runs/1", (route) => route.abort());
  await page.goto("/#/runs/1");
  await expect(page.getByText(/server can't be reached.*Trying again/)).toBeVisible();
  await page.unroute("**/runs/1");
  await expect(page.getByRole("heading", { name: "Draft" })).toBeVisible();
});

test("a failed save keeps the author's words", async ({ page }) => {
  await page.goto("/#/runs/1");
  await row(page, "street safer").getByRole("button").click();
  await evidence(page).getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Edit the sentence").fill("My careful new wording.");
  await page.route("**/runs/1/draft", (route) =>
    route.request().method() === "PUT" ? route.abort() : route.continue(),
  );
  await page.getByRole("button", { name: "Save and check" }).click();
  await expect(page.getByRole("alert")).toContainText("can't be reached");
  await expect(page.getByLabel("Edit the sentence")).toHaveValue("My careful new wording.");
});

test("on a narrow screen the evidence opens below the sentence", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 760 });
  await page.goto("/#/runs/1");
  await expect(row(page, "street safer")).toContainText("What your sources say");
  const overflow = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(await overflow()).toBe(0);
  await page.goto("/#/new");
  await expect(page.getByRole("heading", { name: "Sources", exact: true })).toBeVisible();
  expect(await overflow()).toBe(0);
});

/** Three seconds of silence. The model's answers are scripted. */
function wav(): Buffer {
  const size = 3 * 8000 * 2;
  const file = Buffer.alloc(44 + size);
  file.write("RIFF", 0);
  file.writeUInt32LE(36 + size, 4);
  file.write("WAVEfmt ", 8);
  file.writeUInt32LE(16, 16);
  file.writeUInt16LE(1, 20);
  file.writeUInt16LE(1, 22);
  file.writeUInt32LE(8000, 24);
  file.writeUInt32LE(16000, 28);
  file.writeUInt16LE(2, 32);
  file.writeUInt16LE(16, 34);
  file.write("data", 36);
  file.writeUInt32LE(size, 40);
  return file;
}

test("images and recordings are evidence that can be seen and heard", async ({ page }) => {
  await page.goto("/#/new");
  const picture = await page.screenshot({ clip: { x: 0, y: 0, width: 60, height: 40 } });
  await page.getByText("Add a source", { exact: true }).click();
  await page.getByRole("button", { name: "Upload files" }).click();
  await page.locator("input[type=file]").setInputFiles([
    { name: "tent.png", mimeType: "image/png", buffer: picture },
    { name: "note.wav", mimeType: "audio/wav", buffer: wav() },
  ]);
  await page.getByRole("radio", { name: "I did" }).check();
  await page.getByRole("button", { name: "Add source" }).click();
  await expect(page.getByText("Added “tent”.")).toBeVisible();
  await expect(page.getByText("Added “note”.")).toBeVisible();

  for (const box of await sourceBoxes(page).all()) await box.check();
  await page.getByLabel("What should the post say").fill("Tell people about the tent");
  await page.getByRole("button", { name: "Write the draft" }).click();
  await expect(page.getByText("Not ready yet")).toBeVisible();

  async function add(text: string, result: string) {
    await page.getByRole("button", { name: "Add a sentence" }).click();
    await page.getByLabel("New sentence").fill(text);
    await page.getByRole("button", { name: "Save and check" }).click();
    await expect(row(page, text)).toContainText(result);
    await row(page, text).getByRole("button").click();
  }

  await add("The tent seats 90 people.", "Supported");
  await expect(evidence(page)).toContainText("text in the image");
  const image = evidence(page).getByRole("img", { name: "tent, the original image" });
  await expect(image).toBeVisible();
  await expect
    .poll(() => image.evaluate((i: HTMLImageElement) => i.naturalWidth))
    .toBeGreaterThan(0);

  await add("The tent stands on grass.", "Supported");
  await expect(evidence(page)).toContainText("seen in the image");
  await expect(evidence(page)).toContainText("The original image is the evidence");
  await expect(image).toBeVisible();

  await add("The tent on the grass belongs to a manager.", "No support found");
  await expect(evidence(page)).toContainText("An image alone can't show");
  await expect(image).toBeVisible();

  await add("I painted the sign myself.", "Supported");
  await expect(evidence(page)).toContainText("note, 0:01 to 0:02");
  const sound = evidence(page).locator("audio");
  await expect.poll(() => sound.evaluate((a: HTMLAudioElement) => a.duration)).toBe(3);
  await expect.poll(() => sound.evaluate((a: HTMLAudioElement) => a.currentTime)).toBe(1);
});

test("the author's voice is learnt, edited and used for an X thread", async ({ page }) => {
  await page.goto("/#/voice");
  await expect(page.getByRole("heading", { name: "Your writing voice" })).toBeVisible();
  const samples = [
    "Here is what happened at the garden club. We planted forty bulbs along the fence. It rained, so we worked fast. Nobody minded the mud. By noon the beds were done and the kettle was on. Next month we plan to fix the shed roof before the frost comes. Bring gloves if you can.",
    "Here is what happened on the walk. Twelve of us met at the bridge at eight. The path was wet but clear. We saw two herons near the weir. Lunch was at the old mill. Everyone made it back before dark, tired and happy, with muddy boots and full flasks. We walk again in May.",
    "Here is what happened at the repair cafe. People brought lamps, kettles and one very old radio. We fixed nine of them. Two needed parts we did not have. The radio played again at four. Next time we will bring more fuses and a better soldering iron. All are welcome.",
  ];
  for (const [n, text] of samples.entries()) {
    await page.getByLabel("Something you wrote").fill(text);
    await page.getByRole("button", { name: "Add sample" }).click();
    await expect(page.getByText(`Sample ${n + 1}`, { exact: true })).toBeVisible();
  }
  await page.getByRole("button", { name: "Learn my voice" }).click();
  const profile = page.getByRole("region", { name: "Voice profile" });
  const opening = profile.getByLabel("Voice: openings");
  await expect(opening).toHaveValue("Open with the moment itself, then say why it matters.");
  await expect(profile).toContainText("Seen in 3 samples");
  await opening.fill("Open with the moment itself, then say plainly why it matters.");
  await page.getByRole("button", { name: "Save the voice" }).click();
  await expect(profile).toContainText("Yours");

  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "New draft" }).click();
  await page.getByLabel("Platform").selectOption("x");
  await page.getByRole("combobox", { name: /^Form/ }).selectOption("thread");
  await page.getByLabel("Write in my voice").check();
  for (const box of await sourceBoxes(page).all()) await box.check();
  await page.getByLabel("What should the post say").fill("Tell people about the market");
  await page.getByRole("button", { name: "Write the draft" }).click();
  await expect(page.getByText("X thread · in your voice")).toBeVisible();
  await expect(page.getByText(/^Post 1 of \d+ · \d+ of 270 characters$/)).toBeVisible();
});

const nav = (page: Page) => page.getByRole("navigation", { name: "Main" });

test("the sidebar leads to every page, each with its own title", async ({ page }) => {
  await page.goto("/");
  for (const name of ["New draft", "Sources", "Voice and niche", "How it works", "Settings", "Overview"]) {
    const link = nav(page).getByRole("link", { name, exact: true });
    await link.click();
    await expect(page.getByRole("heading", { level: 1, name, exact: true })).toBeVisible();
    await expect(page).toHaveTitle(`${name} · Contigence`);
    await expect(link).toHaveAttribute("aria-current", "page");
  }
  await page.goto("/#/nowhere");
  await expect(page.getByRole("heading", { name: "There's no page here" })).toBeVisible();
  await page.getByRole("link", { name: "Go to the overview" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
});

test("the overview and the sidebar list the drafts, newest first", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("a.fact[href='#/sources']")).toContainText("4");
  const drafts = page.getByRole("list", { name: "Drafts" }).getByRole("listitem");
  await expect(drafts.first()).toContainText("Tell people about the market");
  await expect(drafts.first()).toContainText("X thread");
  const recent = page.getByRole("complementary", { name: "Contigence" }).getByRole("link", {
    name: /Tell people about the market/,
  });
  await expect(recent.first()).toBeVisible();
  await drafts.first().getByRole("link").click();
  await expect(page).toHaveURL(/#\/runs\/\d+$/);
  await expect(page.getByRole("heading", { level: 1, name: "Tell people about the market" })).toBeVisible();
  await expect(recent.first()).toHaveAttribute("aria-current", "page");
});

test("the sources library opens a source at its passages", async ({ page }) => {
  await page.goto("/#/sources");
  const table = page.getByRole("table", { name: "Your sources" });
  await expect(table.getByRole("row")).toHaveCount(5);
  await expect(table.getByRole("row", { name: /Market diary/ })).toContainText("Mine");
  await expect(table.getByRole("row", { name: /notice/ })).toContainText("Someone else's");
  await table.getByRole("link", { name: "Market diary" }).click();
  await expect(page).toHaveURL(/#\/sources\/S\d+$/);
  await expect(page.getByRole("heading", { level: 1, name: "Market diary" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Passages" })).toContainText("The market had 40 stalls.");
});

test("settings show the setup and keep the defaults for new drafts", async ({ page }) => {
  await page.goto("/#/settings");
  await expect(page.getByRole("status").filter({ hasText: "The local model is ready." })).toBeVisible();
  await expect(page.getByText("lytang/MiniCheck-Flan-T5-Large @")).toBeVisible();
  await expect(page.locator(".pair", { hasText: "Steps per run" })).toContainText("20");

  await page.getByLabel("Platform").selectOption("x");
  await page.getByRole("combobox", { name: /^Form/ }).selectOption("thread");
  await page.getByLabel("Add hashtags made of my sources' words").check();
  await page.goto("/#/new");
  await expect(page.getByLabel("Platform")).toHaveValue("x");
  await expect(page.getByRole("combobox", { name: /^Form/ })).toHaveValue("thread");

  await page.goto("/#/settings");
  await page.getByLabel("Platform").selectOption("linkedin");
  await page.getByLabel("Add hashtags made of my sources' words").uncheck();
  await page.goto("/#/new");
  await expect(page.getByLabel("Platform")).toHaveValue("linkedin");
  await expect(page.getByRole("combobox", { name: /^Form/ })).toHaveCount(0);
});

test("the theme can be chosen and is kept", async ({ page }) => {
  await page.goto("/#/settings");
  const theme = page.getByRole("group", { name: "Theme" });
  await theme.getByRole("button", { name: "Dark" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(theme.getByRole("button", { name: "Dark" })).toHaveAttribute("aria-pressed", "true");
  await theme.getByRole("button", { name: "Like this computer" }).click();
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", /.+/);
});

test("how it works shows the measured results, failures included", async ({ page }) => {
  await page.goto("/#/how");
  await expect(page.getByText("The pre-registered evaluation failed: 4 of 6 targets were missed.")).toBeVisible();
  const results = page.getByRole("table", { name: "Phase 5 results against the pre-registered targets" });
  await expect(results.getByRole("row")).toHaveCount(7);
  await expect(results.getByRole("row", { name: /46\/63 = 73.0%/ })).toContainText("No");
  await expect(page.getByRole("link", { name: "Why it failed (ANALYSIS.md)" })).toHaveAttribute(
    "href",
    /evals\/phase5\/ANALYSIS\.md$/,
  );
});

test("a draft can be read as it will be posted", async ({ page }) => {
  await page.goto("/#/runs/1");
  await expect(page.getByRole("list", { name: "Sentences" })).toBeVisible();
  await page.getByRole("group", { name: "View" }).getByRole("button", { name: "As posted" }).click();
  const posted = page.getByRole("list", { name: "As posted" });
  await expect(posted).toContainText("40 stalls");
  await expect(page.getByRole("list", { name: "Sentences" })).toHaveCount(0);
  await expect(page.getByRole("complementary", { name: "Evidence" })).toHaveCount(0);
  await page.getByRole("group", { name: "View" }).getByRole("button", { name: "Review" }).click();
  await expect(page.getByRole("list", { name: "Sentences" })).toBeVisible();
});
