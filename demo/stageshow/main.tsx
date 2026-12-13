import { installVirtualClock } from "@kit/clock";
import { createRoot } from "react-dom/client";
import GateDemo from "./GateDemo";

const fps = Number(new URLSearchParams(location.search).get("film-fps"));
if (fps > 0) installVirtualClock({ fps, epoch: 0 });
const root = document.getElementById("root");
if (root) createRoot(root).render(<GateDemo />);
