import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDownToLine } from "lucide-react";
import { EventStream } from "../../components/run/EventStream";
import { StageCard } from "../../components/run/StageCard";
import { Button, Card, CardBody, CardHeader, EmptyState, Select } from "../../components/ui";
import { describeEvent } from "../../lib/events";
import { cn } from "../../lib/cn";
import { useRun } from "./useRun";

export default function RunTimeline() {
  const { run, events, live } = useRun();
  const [agent, setAgent] = useState("");
  const [follow, setFollow] = useState(true);
  const box = useRef<HTMLDivElement>(null);

  const agents = useMemo(() => Array.from(new Set(events.map((e) => describeEvent(e).agent))).sort(), [events]);
  const shown = useMemo(() => (agent ? events.filter((e) => describeEvent(e).agent === agent) : events), [events, agent]);

  useEffect(() => { if (follow && box.current) box.current.scrollTop = box.current.scrollHeight; }, [shown.length, follow]);

  if (!run) return null;
  const stages = run.state.stages ?? [];

  return (
    <div className="grid gap-5 xl:grid-cols-5">
      <Card className="xl:col-span-3">
        <CardHeader title={`Stage execution (${stages.length})`} description="Each agent step with its tool calls, summaries, retries and errors." />
        <CardBody className="space-y-2">
          {stages.length === 0 ? <EmptyState title="No stage records yet" hint="Stages are recorded as the workflow progresses." className="border-0 py-8" /> : stages.map((st) => <StageCard key={st.seq} stage={st} />)}
        </CardBody>
      </Card>

      <Card className="flex flex-col xl:col-span-2">
        <CardHeader title={`Event stream (${shown.length})`} description={live ? "Streaming live from the backend" : undefined}
          actions={
            <>
              <div className="w-36"><Select aria-label="Filter by agent" value={agent} onChange={(e) => setAgent(e.target.value)}><option value="">All agents</option>{agents.map((a) => <option key={a}>{a}</option>)}</Select></div>
              <Button size="sm" variant={follow ? "secondary" : "ghost"} aria-pressed={follow} onClick={() => setFollow((f) => !f)} icon={<ArrowDownToLine className={cn("h-3.5 w-3.5", follow && "text-accent")} />}>Follow</Button>
            </>
          } />
        <div ref={box} className="max-h-[36rem] flex-1 overflow-y-auto p-4" onWheel={() => setFollow(false)} onTouchMove={() => setFollow(false)}>
          <EventStream events={shown} empty={agent ? "No events from this agent." : "No events yet."} />
        </div>
      </Card>
    </div>
  );
}
