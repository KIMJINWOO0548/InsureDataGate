import type { Act } from "@kit/act";
import { Badge } from "@kit/controls/Badge";
import { Button } from "@kit/controls/Button";
import { Row } from "@kit/parts/Row";
import { Stage } from "@kit/stage";
import {
	ArrowRight,
	Check,
	CircleCheck,
	CircleX,
	FileJson,
	FileUp,
	FolderOpen,
	Info,
	LockKeyhole,
	Shield,
} from "lucide-react";
import artwork from "../../desktop/InsureDataGate.Desktop/Assets/verification.png";
import "./gate.css";

type Scene = {
	phase: "ready" | "opened" | "checking" | "blocked";
	rule: "spike" | "added";
};
const ready: Scene = { phase: "ready", rule: "spike" };
const poster: Scene = { phase: "blocked", rule: "spike" };

async function inspect(a: Act<Scene>) {
	a.mark("ready");
	await a.wait(900);
	await a.move("open", { duration: 650 });
	await a.click();
	await a.set({ phase: "opened" });
	a.mark("opened");
	await a.wait(450);
	await a.move("manifest", { duration: 620 });
	await a.wait(200);
	await a.click(undefined, { double: true });
	await a.set({ phase: "checking" });
	a.mark("checking");
	await a.wait(1250);
	await a.set(poster);
	a.mark("blocked");
	await a.wait(1500);
	await a.move({ at: "added", x: 0.72 }, { duration: 650 });
	await a.click();
	await a.set({ rule: "added" });
	a.mark("optional");
	await a.wait(1350);
	await a.move({ at: "spike", x: 0.75 }, { duration: 520 });
	await a.click();
	await a.set({ rule: "spike" });
	a.mark("review");
	await a.wait(1550);
	a.mark("done");
}

function Start({ phase }: Scene) {
	return (
		<div className="start" data-visible={phase !== "blocked"}>
			<div className="intro">
				<strong>데이터 출고 검사</strong>
				<img src={artwork} alt="" width="320" height="255" />
				<span>합성 데이터 전용</span>
			</div>
			<div className="setup">
				<strong>새 검사</strong>
				<div className="contract">
					<small>기준 계약</small>
					<b>
						<FileJson />
						contrast.json
					</b>
				</div>
				<div className="hash">
					<span>기대 SHA-256</span>
					<span>
						<Check />
						형식 확인됨
					</span>
				</div>
				<div className="launch" data-busy={phase === "checking"}>
					<Button
						data-target="open"
						data-cursor="hand"
						variant="primary"
						icon={<FileUp />}
					>
						{phase === "checking" || phase === "blocked"
							? "데이터셋 검사 중"
							: "매니페스트 열기"}
					</Button>
					<div className="progress" />
				</div>
			</div>
			<div className="picker" data-visible={phase === "opened"}>
				<div className="files">
					<strong>
						<FolderOpen />
						gate-demo
					</strong>
					<Row className="entry" title="contract.json" lead={<FileJson />} />
					<Row className="entry" title="contrast.json" lead={<FileJson />} />
					<Row
						className="entry"
						title="manifest.json"
						lead={<FileJson />}
						data-target="manifest"
					/>
				</div>
			</div>
		</div>
	);
}

function Result({ phase, rule, compact }: Scene & { compact: boolean }) {
	const show = phase === "blocked";
	return (
		<div
			className="result"
			data-visible={show}
			data-verdict={show ? "BLOCK" : undefined}
		>
			<div className="headline">
				<div className="verdict">
					<CircleX />
					출고 보류<Badge tone="danger">BLOCK</Badge>
				</div>
				<div className="gates">
					<span>
						무결성
						<b>
							<CircleCheck />
							PASS
						</b>
					</span>
					<span>
						개인정보
						<b>
							<CircleCheck />
							PASS
						</b>
					</span>
					<span>
						데이터 계약
						<b className="fail">
							<CircleX />
							FAIL
						</b>
					</span>
				</div>
			</div>
			<div className="panes">
				<section className="issues">
					<h2>
						검사 항목 <small>2건</small>
					</h2>
					<Row
						className="entry"
						data-target="spike"
						title="NULL 비율 급증"
						pad={compact ? 6 : 18}
						subtitle={compact ? undefined : "CONTRACT_NULL_SPIKE"}
						selected={rule === "spike"}
						lead={<CircleX className="fail" />}
						meta="실패"
					/>
					<Row
						className="entry"
						data-target="added"
						title="선택 열 추가"
						pad={compact ? 6 : 18}
						subtitle={compact ? undefined : "CONTRACT_COLUMN_ADDED"}
						selected={rule === "added"}
						lead={<Info />}
						meta="정보"
					/>
				</section>
				<section className="evidence">
					<div data-visible={rule === "spike"}>
						<h2>NULL 비율 급증</h2>
						<div className="measure">
							<div className="delta">
								<span>접수 경로</span>
								<b>+10%p</b>
							</div>
							<div className="samples">
								<span>
									기준 <b>0 / 30</b>
								</span>
								<ArrowRight />
								<span>
									후보 <b>3 / 30</b>
								</span>
							</div>
							<div className="cells" aria-hidden="true">
								{Array.from({ length: 30 }, (_, i) => (
									<i key={String(i + 1)} />
								))}
							</div>
						</div>
						<p>접수 경로가 비어 있는 3건을 확인하세요.</p>
					</div>
					<div data-visible={rule === "added"}>
						<h2>선택 열 추가</h2>
						<div className="addition">
							<Info />
							<b>document_count</b>
							<span>NULL 허용</span>
						</div>
						<p>선택 열 추가만으로는 차단되지 않습니다.</p>
					</div>
				</section>
			</div>
			<div className="locked">
				<LockKeyhole />
				내보내기 차단
			</div>
		</div>
	);
}

export default function GateDemo() {
	return (
		<Stage<Scene>
			className="demo"
			width={1280}
			height={720}
			compact={{ below: 700, width: 390, height: 460 }}
			initial={ready}
			poster={poster}
			script={inspect}
			play="once"
			greys="cool"
			accent="#2855ce"
			fidelity="realistic"
			cursor={{
				at: { wide: { x: 1130, y: 380 }, compact: { x: 338, y: 268 } },
				style: "arrow",
				ripple: true,
				idle: 850,
			}}
		>
			{(scene, _rect, layout) => (
				<div className="workspace">
					<header>
						<Shield />
						InsureDataGate<span>오프라인</span>
						<small>합성 데이터 실습</small>
					</header>
					<Start {...scene} />
					<Result {...scene} compact={layout === "compact"} />
				</div>
			)}
		</Stage>
	);
}
