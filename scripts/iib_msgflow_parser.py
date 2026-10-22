"""
iib_msgflow_parser.py — parse an IIB/ACE .msgflow file (EMF/XMI XML) into a simple
node/connection graph, and propose the Boomi shape for each node.

.msgflow files are XMI documents. Nodes appear as <nodes> elements with an xmi:type like
"ComIbmMQInput.msgnode:FCMComposite_1" or "ComIbmJavaCompute.msgnode:FCMComposite_1", plus a
"translation" child holding the display name. Connections appear as <connections> elements
referencing source/target node IDs and terminal names.

This is a best-effort structural parser aimed at feeding the scoring/blueprint pipeline —
not a full EMF/XMI implementation. It degrades gracefully (marks a node "unrecognized-type"
rather than throwing) so /analyze can still report on the rest of a flow if one node is
unusual.

Usage:
    python scripts/iib_msgflow_parser.py path/to/Flow.msgflow
    python scripts/iib_msgflow_parser.py path/to/Flow.msgflow --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from lxml import etree

# Map the tail of the xmi:type attribute (after the last '.') to a canonical node-type key.
# e.g. "ComIbmMQInput.msgnode:FCMComposite_1" -> "MQInput"
NODE_TYPE_PATTERN = re.compile(r"ComIbm([A-Za-z]+?)(?:\.msgnode)?[:.]")

# Canonical node type -> proposed Boomi shape, and difficulty tier, per copilot-instructions.md
NODE_TYPE_TO_BOOMI = {
    "MQInput": ("Connector Listener (Start Shape, MQ)", "green"),
    "HTTPInput": ("Connector Listener (Start Shape, HTTP)", "green"),
    "SOAPInput": ("Connector Listener (Start Shape, SOAP)", "green"),
    "Compute": ("Map Shape / Data Process Shape (depends on ESQL)", "green"),
    "Filter": ("Decision Shape", "green"),
    "RouteToLabel": ("Route Shape / Decision chain", "amber"),
    "JavaCompute": ("Map / Groovy Script / Data Process / Custom Extension (depends on code)", "amber"),
    "MQOutput": ("Connector Shape (Send, MQ)", "green"),
    "HTTPRequest": ("Connector Shape (Send, HTTP Client)", "green"),
    "SOAPRequest": ("Connector Shape (Send, Web Services Client)", "green"),
    "TryCatch": ("Try/Catch Shape", "green"),
    "Collector": ("Data Process Shape (custom) — verify aggregation semantics", "red"),
    "Aggregate": ("Data Process Shape (custom) — verify aggregation semantics", "red"),
    "Database": ("Connector Shape (Database)", "green"),
    "FlowOrder": ("Sequential shape ordering (structural, no direct shape)", "green"),
    "Label": ("Structural marker — no Boomi shape", "green"),
    "SubFlow": ("Sub-process invocation", "amber"),
}


@dataclass
class MsgflowNode:
    node_id: str
    name: str
    raw_type: str
    canonical_type: str
    boomi_shape: str
    tier: str
    esql_module: str | None = None
    java_class: str | None = None


@dataclass
class MsgflowConnection:
    source_node: str
    source_terminal: str
    target_node: str
    target_terminal: str


@dataclass
class MsgflowGraph:
    flow_name: str
    nodes: list[MsgflowNode] = field(default_factory=list)
    connections: list[MsgflowConnection] = field(default_factory=list)
    unrecognized_types: list[str] = field(default_factory=list)


def _canonical_type(xmi_type: str) -> str:
    m = NODE_TYPE_PATTERN.search(xmi_type)
    return m.group(1) if m else xmi_type


def parse_msgflow(path: Path) -> MsgflowGraph:
    tree = etree.parse(str(path))
    root = tree.getroot()
    ns = {k: v for k, v in root.nsmap.items() if k}

    graph = MsgflowGraph(flow_name=path.stem)

    # Nodes: elements named "nodes" carrying an xmi:type attribute.
    for node_el in root.iter():
        tag = etree.QName(node_el).localname
        if tag != "nodes":
            continue
        xmi_type = node_el.get("{http://www.omg.org/XMI}type") or node_el.get("xmi:type") or ""
        canonical = _canonical_type(xmi_type)
        node_id = node_el.get("{http://www.omg.org/XMI}id") or node_el.get("xmi:id") or ""

        # Display name is usually on a nested "translation" element's "text" attribute,
        # falling back to a "name"/"nodeLabel" property.
        name = node_el.get("nodeLabel") or node_el.get("name") or canonical
        for child in node_el.iter():
            if etree.QName(child).localname == "translation":
                text = child.get("text")
                if text:
                    name = text
                    break

        boomi_shape, tier = NODE_TYPE_TO_BOOMI.get(
            canonical, ("Unrecognized — manual review required", "red")
        )
        if canonical not in NODE_TYPE_TO_BOOMI:
            graph.unrecognized_types.append(canonical)

        esql_module = node_el.get("computeExpression") or None
        if esql_module:
            # Typically formatted like "esql://routine/#PackageName.ModuleName.Main"
            esql_module = esql_module.split("#")[-1] if "#" in esql_module else esql_module

        java_class = node_el.get("javaClass") or None

        graph.nodes.append(
            MsgflowNode(
                node_id=node_id,
                name=name,
                raw_type=xmi_type,
                canonical_type=canonical,
                boomi_shape=boomi_shape,
                tier=tier,
                esql_module=esql_module,
                java_class=java_class,
            )
        )

    # Connections: elements named "connections" with sourceNode/targetNode attributes.
    for conn_el in root.iter():
        tag = etree.QName(conn_el).localname
        if tag != "connections":
            continue
        graph.connections.append(
            MsgflowConnection(
                source_node=conn_el.get("sourceNode", ""),
                source_terminal=conn_el.get("sourceTerminalName", ""),
                target_node=conn_el.get("targetNode", ""),
                target_terminal=conn_el.get("targetTerminalName", ""),
            )
        )

    return graph


def graph_to_dict(graph: MsgflowGraph) -> dict:
    return {
        "flow_name": graph.flow_name,
        "nodes": [asdict(n) for n in graph.nodes],
        "connections": [asdict(c) for c in graph.connections],
        "unrecognized_types": sorted(set(graph.unrecognized_types)),
    }


def print_summary(graph: MsgflowGraph) -> None:
    print(f"Flow: {graph.flow_name}")
    print(f"  Nodes: {len(graph.nodes)}   Connections: {len(graph.connections)}")
    for n in graph.nodes:
        extra = ""
        if n.esql_module:
            extra += f"  [ESQL: {n.esql_module}]"
        if n.java_class:
            extra += f"  [Java: {n.java_class}]"
        print(f"    - {n.name} ({n.canonical_type}) -> {n.boomi_shape} [{n.tier}]{extra}")
    if graph.unrecognized_types:
        print(f"  Unrecognized node types (flagged RED): {sorted(set(graph.unrecognized_types))}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("msgflow_path", type=Path)
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of a summary")
    args = parser.parse_args()

    if not args.msgflow_path.exists():
        print(f"File not found: {args.msgflow_path}", file=sys.stderr)
        return 1

    graph = parse_msgflow(args.msgflow_path)

    if args.json:
        print(json.dumps(graph_to_dict(graph), indent=2))
    else:
        print_summary(graph)
    return 0


if __name__ == "__main__":
    sys.exit(main())
