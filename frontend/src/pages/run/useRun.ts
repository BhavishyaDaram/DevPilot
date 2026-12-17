import { useOutletContext } from "react-router-dom";
import type { LiveRun } from "../../hooks";

/** The live run (state + SSE events) shared by every run view through the router outlet. */
export const useRun = (): LiveRun => useOutletContext<LiveRun>();
