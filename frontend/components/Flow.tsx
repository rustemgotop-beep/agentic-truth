"use client";
import { useMemo, useRef, useState } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MarkerType,
  useNodesState,
  type ReactFlowInstance,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  ChevronLeft,
  ChevronRight,
  Maximize2,
  Minimize2,
  Network,
} from "lucide-react";
import { layout, relation } from "../lib/graph";
import type { Evidence, Result } from "../lib/schema";
import { MathText } from "./ui";

const kinds: Record<string, string> = {
  Claim: "Утверждение",
  Evidence: "Обоснование",
  Source: "Источник",
  Verification: "Проверка",
};
const name = (id: string) =>
  (
    ({
      Assumptions: "Условия",
      Proof: "Разбор",
      Claim: "Утверждение",
    }) as Record<string, string>
  )[id] ||
  id.replace("Source_", "Источник ").replace(/^(Step_|s)(\d+)$/, "Шаг $2");

export default function Flow({
  graph,
  result,
}: {
  graph: Evidence;
  result: Result;
}) {
  const steps = graph.nodes.filter((n) => /^(Step_|s)\d+$/.test(n.id));
  const [id, select] = useState(
    steps[0]?.id ??
      graph.nodes.find((n) => n.id === "Proof")?.id ??
      graph.nodes[0].id,
  );
  const [all, include] = useState(false),
    [large, expand] = useState(false);
  const connected = useMemo(
    () => new Set(graph.edges.flatMap((e) => [e.from, e.to])),
    [graph],
  );
  const annotated = useMemo(
    () =>
      graph.nodes.map((node) => {
        const description =
          node.id === "Proof"
            ? result.proof?.conclusion || result.pro_evidence?.split("\n")[0]
            : node.id === "Assumptions"
              ? result.assumptions?.join(" · ")
              : node.id === "SymPy"
                ? result.sympy_result
                : result.proof?.steps.find((s) => s.id === node.id)?.statement;
        return { ...node, label: description?.slice(0, 120) || node.label };
      }),
    [graph, result],
  );
  const visible = useMemo(
    () => ({
      ...graph,
      nodes: annotated.filter(
        (n) => all || !connected.size || connected.has(n.id),
      ),
    }),
    [graph, annotated, connected, all],
  );
  const selected = visible.nodes.find((n) => n.id === id) ?? visible.nodes[0];
  const index = steps.findIndex((s) => s.id === selected.id);
  const related = graph.edges.filter((e) =>
    [e.from, e.to].includes(selected.id),
  );
  const step = result.proof?.steps.find((s) => s.id === selected.id);
  const source =
    result.retrieved_chunks?.[
      Number(selected.id.match(/^Source_(\d+)$/)?.[1]) - 1
    ];
  const api = useRef<ReactFlowInstance | null>(null);
  function focus(next: string) {
    if (!all && connected.size && !connected.has(next)) {
      include(true);
      select(next);
      return;
    }
    const node = api.current?.getNode(next);
    if (!node) return;
    select(next);
    void api.current?.setCenter(node.position.x + 108, node.position.y + 42, {
      zoom: 1,
    });
  }
  return (
    <div className="stack">
      <div className="row flex-wrap">
        <span className="row fine">
          <Network />
          {visible.nodes.length} из {graph.nodes.length} узлов
        </span>
        {connected.size > 0 && connected.size < graph.nodes.length && (
          <label className="row">
            <input
              type="checkbox"
              checked={all}
              onChange={(e) => {
                include(e.target.checked);
                if (!e.target.checked && !connected.has(id))
                  select(graph.nodes.find((n) => connected.has(n.id))!.id);
              }}
            />
            Показать и узлы без связей
          </label>
        )}
        <button
          type="button"
          className="tool ml-auto"
          onClick={() => expand(!large)}
        >
          {large ? <Minimize2 /> : <Maximize2 />}
          {large ? "Свернуть" : "Увеличить"}
        </button>
      </div>
      <div className="row graphPicker">
        <select
          aria-label="Узел графа"
          value={selected.id}
          onChange={(e) => focus(e.target.value)}
        >
          {visible.nodes.map((n) => (
            <option key={n.id} value={n.id}>
              {name(n.id)}
              {name(n.id) !== kinds[n.type] &&
                " · " + (kinds[n.type] || n.type)}
            </option>
          ))}
        </select>

        {steps.length > 1 && (
          <div className="row stepSwitcher">
            <button
              type="button"
              className="icon"
              disabled={index <= 0}
              title="Предыдущий шаг"
              aria-label="Предыдущий шаг"
              onClick={() => focus(steps[index - 1].id)}
            >
              <ChevronLeft />
            </button>
            <span>
              {index >= 0 ? index + 1 + " / " + steps.length : "К шагам"}
            </span>
            <button
              type="button"
              className="icon"
              disabled={index === steps.length - 1}
              title="Следующий шаг"
              aria-label="Следующий шаг"
              onClick={() => focus(steps[index + 1].id)}
            >
              <ChevronRight />
            </button>
          </div>
        )}
      </div>
      <div className={"graph" + (large ? " tall" : "")}>
        <Canvas
          key={String(all)}
          graph={visible}
          id={selected.id}
          select={focus}
          init={(instance) => {
            api.current = instance;
          }}
        />
      </div>
      <div className="nodeInfo stack">
        <MathText>
          {step?.statement ||
            source?.content ||
            (selected.id === "Proof"
              ? result.proof?.conclusion || result.pro_evidence
              : selected.id === "Assumptions"
                ? result.assumptions?.join("\n\n")
                : selected.id === "SymPy"
                  ? result.sympy_result
                  : "") ||
            selected.label}
        </MathText>
        <MathText>{step?.justification}</MathText>
        {related.map((e, i) => (
          <div className="row flex-wrap" key={i}>
            <button className="link" onClick={() => focus(e.from)}>
              {name(e.from)}
            </button>{" "}
            → {relation[e.relation] || e.relation} →{" "}
            <button className="link" onClick={() => focus(e.to)}>
              {name(e.to)}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

function Canvas({
  graph,
  id,
  select,
  init,
}: {
  graph: Evidence;
  id: string;
  select: (id: string) => void;
  init: (instance: ReactFlowInstance) => void;
}) {
  const initial = useMemo(
    () =>
      layout(graph).map((n) => ({
        ...n,
        ariaLabel: name(n.id) + " — " + n.data.label,
        data: {
          label: (
            <>
              <strong>{name(n.id)}</strong>
              {n.data.label !== name(n.id) && <span>{n.data.label}</span>}
            </>
          ),
        },
      })),
    [graph],
  );
  const [nodes, , onChange] = useNodesState<Node>(initial);
  const edges = graph.edges.map((e, i) => {
    const highlighted = e.from === id || e.to === id;
    return {
      id: String(i),
      source: e.from,
      target: e.to,
      label: highlighted ? relation[e.relation] || e.relation : undefined,
      style: {
        stroke: highlighted ? "var(--accent)" : "var(--muted)",
        strokeWidth: highlighted ? 2 : 1,
        opacity: highlighted ? 1 : 0.6,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: highlighted ? "var(--accent)" : "var(--muted)",
      },
    };
  });
  return (
    <ReactFlow<Node, Edge>
      nodes={nodes.map((n) => ({
        ...n,
        className: n.id === id ? "current" : "",
      }))}
      ariaLabelConfig={{
        "controls.ariaLabel": "Управление графом",
        "controls.zoomIn.ariaLabel": "Приблизить",
        "controls.zoomOut.ariaLabel": "Отдалить",
        "controls.fitView.ariaLabel": "Показать весь граф",
      }}
      edges={edges}
      fitView
      fitViewOptions={
        initial.length > 4
          ? { nodes: [{ id }], padding: 0.15, maxZoom: 0.95 }
          : { padding: 0.18, maxZoom: 1 }
      }
      minZoom={0.05}
      nodesConnectable={false}
      deleteKeyCode={null}
      onInit={init}
      onNodesChange={onChange}
      onNodeClick={(_, n) => select(n.id)}
    >
      <Controls
        showInteractive={false}
        fitViewOptions={{ padding: 0.14, maxZoom: 1 }}
      />
      <Background />
    </ReactFlow>
  );
}
