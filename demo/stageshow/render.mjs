import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { join, resolve } from "node:path";
import { pipeline } from "node:stream/promises";
import { fileURLToPath, pathToFileURL } from "node:url";

const [destination, mode, ...extra] = process.argv.slice(2);
assert(
	destination &&
		(!mode || mode === "--proof" || mode === "--serve") &&
		!extra.length,
	"Usage: node render.mjs NEW_DIR [--proof|--serve]",
);
const out = resolve(destination);
await mkdir(out);
const root = fileURLToPath(new URL("./", import.meta.url));
const { STAGESHOW_ROOT, DEMO_NODE_MODULES, PLAYWRIGHT_CORE_PATH, CHROME_PATH } =
	process.env;
assert(
	STAGESHOW_ROOT && (mode === "--serve" || CHROME_PATH),
	"Set STAGESHOW_ROOT and CHROME_PATH.",
);
const modules = resolve(DEMO_NODE_MODULES || join(root, "node_modules"));
const requireDemo = createRequire(join(modules, "..", "package.json"));
const { build, preview } = await import(
	pathToFileURL(requireDemo.resolve("vite"))
);
const base = join(out, "insuredatagate-stageshow");
const desktop = { width: 1280, height: 720 };
const fps = 30;
const count = 12 * fps;
const marks = new Map();
const errors = [];

// Only serve the compiled scene. The checkout and local kit are outside the HTTP root.
const config = {
	root,
	configFile: false,
	publicDir: false,
	envDir: false,
	logLevel: "warn",
	esbuild: { jsx: "automatic" },
	resolve: {
		alias: {
			"@kit": resolve(STAGESHOW_ROOT, "kit"),
			react: join(modules, "react"),
			"react-dom": join(modules, "react-dom"),
			"lucide-react": join(modules, "lucide-react"),
		},
	},
	build: { outDir: join(out, "preview"), emptyOutDir: false },
	preview: { host: "127.0.0.1", port: 0 },
};
await build(config);
const server = await preview(config);
const url = server.resolvedUrls.local[0];
let browser;

async function openScene(viewport, recording = false) {
	const page = await browser.newPage({
		viewport,
		reducedMotion: recording ? "no-preference" : "reduce",
		serviceWorkers: "block",
	});
	page.on("pageerror", (e) => errors.push(e.message));
	await page.route("**/*", (route) => {
		if (route.request().url().startsWith(url)) return route.continue();
		errors.push("External request blocked");
		return route.abort();
	});
	await page.goto(recording ? `${url}?film-fps=30` : url);
	await page.locator(".ss-stage").waitFor({ state: "attached" });
	await page.evaluate(() => document.fonts.ready);
	return page;
}

async function poster(viewport, path) {
	const page = await openScene(viewport);
	const result = page.locator('[data-verdict="BLOCK"]');
	await result.waitFor();
	const clipped = await page.locator(".ss-row__title").evaluateAll((labels) =>
		labels.some((label) => {
			const { lineHeight, fontSize } = getComputedStyle(label);
			return (
				label.scrollWidth > label.clientWidth ||
				Number.parseFloat(lineHeight) < Number.parseFloat(fontSize) * 1.15
			);
		}),
	);
	assert(!clipped, "Row label clipped or line height too short");
	for (const label of ["출고 보류", "10%p", "내보내기 차단"]) {
		await result.getByText(label).first().waitFor({ state: "visible" });
	}
	await page.screenshot({ path, animations: "disabled" });
	await page.close();
}

async function* frames() {
	const page = await openScene(desktop, true);
	const cdp = await page.context().newCDPSession(page);
	await page.evaluate(async () => {
		const clock = window.__stageshow.clock;
		for (let i = 0; i < 90; i++) {
			if (document.querySelector('.ss-stage[data-mark="ready"]')) return;
			await clock.flushLayout();
			await clock.step();
		}
		throw new Error("Missing ready mark");
	});
	for (let frame = 0; frame < count; frame++) {
		const mark = await page.evaluate(async (advance) => {
			if (advance) await window.__stageshow.clock.step();
			return document.querySelector(".ss-stage").dataset.mark;
		}, frame > 0);
		const first = mark && !marks.has(mark);
		if (first) marks.set(mark, frame);
		// Keep rehearsal stills half a second beyond each transition.
		const settled = frame === marks.get(mark) + Math.round(fps / 2);
		if (mode && !settled) continue;
		const shot = await cdp.send("Page.captureScreenshot", {
			format: "png",
			optimizeForSpeed: true,
		});
		const png = Buffer.from(shot.data, "base64");
		if (settled)
			await writeFile(join(out, `frame-${mark}.png`), png, {
				flag: "wx",
			});
		yield png;
	}
	await page.close();
	assert.deepEqual(
		[...marks.keys()],
		["ready", "opened", "checking", "blocked", "optional", "review", "done"],
	);
	assert.deepEqual(errors, []);
	console.log("Stageshow frames", Object.fromEntries(marks));
}

async function render() {
	const { chromium } = await import(
		pathToFileURL(
			PLAYWRIGHT_CORE_PATH
				? join(PLAYWRIGHT_CORE_PATH, "index.mjs")
				: requireDemo.resolve("playwright-core"),
		)
	);
	browser = await chromium.launch({ executablePath: CHROME_PATH });
	await poster(desktop, `${base}.png`);
	await poster({ width: 390, height: 460 }, join(out, "compact.png"));
	if (mode) {
		for await (const _ of frames()) {
			/* Validate every tick, capture only keyframes. */
		}
	} else {
		const encoder = spawn(
			"ffmpeg",
			[
				"-v",
				"error",
				"-n",
				"-f",
				"image2pipe",
				"-framerate",
				String(fps),
				"-i",
				"-",
				"-c:v",
				"libx264",
				"-crf",
				"16",
				"-pix_fmt",
				"yuv420p",
				"-movflags",
				"+faststart",
				`${base}.mp4`,
			],
			{ stdio: ["pipe", "ignore", "inherit"] },
		);
		const [[status]] = await Promise.all([
			once(encoder, "close"),
			pipeline(frames(), encoder.stdin),
		]);
		assert.equal(status, 0);
		const video = execFileSync("ffprobe", [
			"-v",
			"error",
			"-select_streams",
			"v:0",
			"-count_frames",
			"-show_entries",
			"stream=nb_read_frames",
			"-of",
			"csv=p=0",
			`${base}.mp4`,
		]);
		assert.equal(Number(video), count);
		execFileSync("ffmpeg", [
			"-v",
			"error",
			"-n",
			"-i",
			`${base}.mp4`,
			"-filter_complex",
			"fps=10,scale=800:450:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=bayer",
			"-loop",
			"-1",
			`${base}.gif`,
		]);
	}
}

try {
	if (mode === "--serve") {
		console.log(url);
		await once(process, "SIGINT");
	} else {
		await render();
	}
} finally {
	await browser?.close();
	await server.close();
}
