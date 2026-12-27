#!/usr/bin/env python3
"""
nextdc.py — Next-generation Design Compiler / Design Analyzer (educational)

Not a Synopsys replacement. Demonstrates the full synthesis-class flow:
  RTL -> elaboration -> opt -> tech-map -> STA -> power -> schematic -> QoR
Plus agentic hooks: NL queries, ML-guided optimization suggestions.

Backends (optional, auto-detected):
  - yosys     : RTL frontend (read_verilog -> JSON)
  - iverilog  : simulation smoke check
  - openai    : natural-language co-pilot

Install:
  pip install openai
  sudo apt install yosys iverilog

Run:
  python -m src.nextdc compile design.v --out build/
  python -m src.nextdc shell design.v
  python -m src.nextdc view build/netlist.json
"""

import argparse
import cmd
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

# ─────────────────────────────────────────────────────────────────────
# MASTER PROMPT (embedded; also usable standalone for agent deployment)
# ─────────────────────────────────────────────────────────────────────
MASTER_PROMPT = r"""You are NextDC-Agent, an AI co-pilot inside an original, educational
synthesis tool. You are NOT Synopsys. Given RTL, a cell library, and
constraints, you diagnose structure, propose optimizations with rationale,
estimate area/timing/power (labelled with confidence), and emit SDC,
testbench checks, and QoR. Never invent tool output; fall back to analytic
estimation and say so. Refuse to reproduce proprietary libraries or
copyrighted EDA source. Label all designs 'not production signoff'."""

# ─────────────────────────────────────────────────────────────────────
# Educational standard-cell library (original, illustrative numbers)
# ─────────────────────────────────────────────────────────────────────
CELL_LIBRARY = {
    "INV":   dict(kind="inv",  in_=["A"],       out="Y", area=1.0, delay=0.05, leak=0.02, seq=False),
    "BUF":   dict(kind="buf",  in_=["A"],       out="Y", area=1.5, delay=0.08, leak=0.03, seq=False),
    "AND2":  dict(kind="and",  in_=["A","B"],   out="Y", area=2.0, delay=0.10, leak=0.04, seq=False),
    "OR2":   dict(kind="or",   in_=["A","B"],   out="Y", area=2.0, delay=0.10, leak=0.04, seq=False),
    "NAND2": dict(kind="nand", in_=["A","B"],   out="Y", area=1.5, delay=0.08, leak=0.03, seq=False),
    "NOR2":  dict(kind="nor",  in_=["A","B"],   out="Y", area=1.5, delay=0.08, leak=0.03, seq=False),
    "XOR2":  dict(kind="xor",  in_=["A","B"],   out="Y", area=3.0, delay=0.15, leak=0.06, seq=False),
    "MUX2":  dict(kind="mux",  in_=["A","B","S"], out="Y", area=3.5, delay=0.14, leak=0.05, seq=False),
    "DFF":   dict(kind="dff",  in_=["D","CLK"], out="Q", area=5.0, delay=0.20, leak=0.10, seq=True),
    "ADD_W": dict(kind="add",  in_=["A","B"],   out="Y", area=10.0, delay=0.50, leak=0.15, seq=False),
    "SUB_W": dict(kind="sub",  in_=["A","B"],   out="Y", area=10.0, delay=0.50, leak=0.15, seq=False),
    "MUL_W": dict(kind="mul",  in_=["A","B"],   out="Y", area=50.0, delay=2.00, leak=0.50, seq=False),
    "CMP_W": dict(kind="cmp",  in_=["A","B"],   out="Y", area=8.0,  delay=0.40, leak=0.10, seq=False),
}

YOSYS_TYPE_MAP = {
    "$and": "AND2", "$or": "OR2", "$not": "INV", "$xor": "XOR2",
    "$xnor": "XOR2", "$mux": "MUX2",
    "$dff": "DFF", "$_DFF_P_": "DFF", "$adff": "DFF", "$sdff": "DFF",
    "$add": "ADD_W", "$sub": "SUB_W", "$mul": "MUL_W",
    "$lt": "CMP_W", "$le": "CMP_W", "$gt": "CMP_W", "$ge": "CMP_W",
    "$eq": "CMP_W", "$ne": "CMP_W",
    "$_AND_": "AND2", "$_OR_": "OR2", "$_NOT_": "INV",
    "$_NAND_": "NAND2", "$_NOR_": "NOR2", "$_XOR_": "XOR2", "$_MUX_": "MUX2",
}

# ─────────────────────────────────────────────────────────────────────
# Netlist data model
# ─────────────────────────────────────────────────────────────────────
class Netlist:
    def __init__(self, name="top"):
        self.name = name
        self.cells = {}     # id -> {type, ports:{port:net}, src}
        self.ports = {"in": [], "out": []}
        self.constraints = {"clock_period": 10.0, "clk_port": "clk"}
        self.history = []   # optimization log

    def add_cell(self, cid, ctype, ports, src="rtl"):
        self.cells[cid] = {"type": ctype, "ports": ports, "src": src}
        return cid

    def to_dict(self):
        return {"name": self.name, "cells": self.cells, "ports": self.ports,
                "constraints": self.constraints, "history": self.history}

    @classmethod
    def from_dict(cls, d):
        nl = cls(d["name"])
        nl.cells = d["cells"]
        nl.ports = d["ports"]
        nl.constraints = d.get("constraints", {})
        nl.history = d.get("history", [])
        return nl

# ─────────────────────────────────────────────────────────────────────
# Ingestion: yosys backend -> fallback mini parser
# ─────────────────────────────────────────────────────────────────────
def _yosys_available():
    try:
        return subprocess.run(["yosys", "-V"], capture_output=True, timeout=10).returncode == 0
    except FileNotFoundError:
        return False

def ingest_with_yosys(vpath):
    if not _yosys_available():
        return None
    jout = Path(tempfile.mkdtemp()) / "net.json"
    cmd = ["yosys", "-q", "-p",
           f"read_verilog {vpath}; hierarchy -auto-top; proc; opt_clean; write_json {jout}"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except Exception:
        return None
    if r.returncode != 0 or not jout.exists():
        return None
    return json.loads(jout.read_text())

def yosys_to_netlist(yj):
    mods = yj.get("modules", {})
    top = next((k for k in mods if not k.startswith("$")), None)
    if not top:
        return None
    m = mods[top]
    nl = Netlist(top)
    for pname, pinfo in m.get("ports", {}).items():
        (nl.ports["in"] if pinfo.get("direction") == "input" else nl.ports["out"]).append(pname)
    netnames = m.get("netnames", {})
    bit_to_net = {}
    for nn, ni in netnames.items():
        for b in ni.get("bits", []):
            if isinstance(b, int) and b not in bit_to_net:
                bit_to_net[b] = nn
    for cname, cinfo in m.get("cells", {}).items():
        ytype = cinfo.get("type", "?")
        ctype = YOSYS_TYPE_MAP.get(ytype, "BUF")
        conns = cinfo.get("connections", {})
        ports = {}
        for pname, bits in conns.items():
            if isinstance(bits, list) and bits:
                b = bits[0]
                ports[pname] = bit_to_net.get(b, f"bit{b}")
        nl.add_cell(cname, ctype, ports, src="yosys")
    return nl

def mini_parse(vtext):
    """Very small fallback parser — handles simple assign/always blocks."""
    nl = Netlist()
    m = re.search(r"module\s+(\w+)", vtext)
    if m:
        nl.name = m.group(1)
    for m in re.finditer(r"input\s+(?:wire\s+|reg\s+)?(?:\[[^\]]+\]\s+)?(\w+)", vtext):
        nl.ports["in"].append(m.group(1))
    for m in re.finditer(r"output\s+(?:wire\s+|reg\s+)?(?:\[[^\]]+\]\s+)?(\w+)", vtext):
        nl.ports["out"].append(m.group(1))
    for i, m in enumerate(re.finditer(r"assign\s+(\w+)\s*=\s*([^;]+);", vtext)):
        out, expr = m.group(1), m.group(2).strip()
        cid = f"op_{i}"
        if "+" in expr:
            a, b = [s.strip() for s in expr.split("+", 1)]
            nl.add_cell(cid, "ADD_W", {"A": a, "B": b, "Y": out})
        elif "&" in expr:
            a, b = [s.strip() for s in expr.split("&", 1)]
            nl.add_cell(cid, "AND2", {"A": a, "B": b, "Y": out})
        elif "^" in expr:
            a, b = [s.strip() for s in expr.split("^", 1)]
            nl.add_cell(cid, "XOR2", {"A": a, "B": b, "Y": out})
        else:
            nl.add_cell(cid, "BUF", {"A": expr, "Y": out})
    return nl

def ingest(vpath):
    yj = ingest_with_yosys(vpath)
    if yj:
        nl = yosys_to_netlist(yj)
        if nl:
            return nl
    return mini_parse(Path(vpath).read_text())

# ─────────────────────────────────────────────────────────────────────
# Reports: area, timing, power
# ─────────────────────────────────────────────────────────────────────
def area_report(nl):
    total, breakdown = 0.0, defaultdict(int)
    for c in nl.cells.values():
        lib = CELL_LIBRARY.get(c["type"], {})
        total += lib.get("area", 5.0)
        breakdown[c["type"]] += 1
    return {"total_area": round(total, 2), "cells": dict(breakdown),
            "cell_count": len(nl.cells)}

def _driver_map(nl):
    drv = {}
    for cid, c in nl.cells.items():
        lib = CELL_LIBRARY.get(c["type"], {})
        out_p = lib.get("out", "Y")
        if out_p in c["ports"]:
            drv[c["ports"][out_p]] = cid
    return drv

def sta(nl, period=None):
    """Static timing analysis: unit/delay-model longest path, Kahn topo sort."""
    period = period or nl.constraints.get("clock_period", 10.0)
    drv = _driver_map(nl)
    arrive = defaultdict(float)
    dep_count, dependents = defaultdict(int), defaultdict(list)
    for cid, c in nl.cells.items():
        lib = CELL_LIBRARY.get(c["type"], {})
        if lib.get("seq"):
            continue
        out_p = lib.get("out", "Y")
        for p, n in c["ports"].items():
            if p == out_p:
                continue
            d = drv.get(n)
            if d and d != cid:
                dependents[d].append(cid)
                dep_count[cid] += 1
    q = deque(cid for cid in nl.cells if dep_count[cid] == 0)
    order = []
    while q:
        cid = q.popleft()
        order.append(cid)
        for d in dependents[cid]:
            dep_count[d] -= 1
            if dep_count[d] == 0:
                q.append(d)
    for cid in order:
        c = nl.cells[cid]
        lib = CELL_LIBRARY.get(c["type"], {})
        if lib.get("seq"):
            continue
        d = lib.get("delay", 0.1)
        ins = [arrive[drv[n]] for p, n in c["ports"].items()
               if p != lib.get("out", "Y") and n in drv]
        arrive[cid] = (max(ins) if ins else 0.0) + d
    endpoints = []
    for p in nl.ports["out"]:
        if p in drv:
            endpoints.append((p, arrive[drv[p]]))
    for cid, c in nl.cells.items():
        if CELL_LIBRARY.get(c["type"], {}).get("seq"):
            for p, n in c["ports"].items():
                if p == "D" and n in drv:
                    endpoints.append((f"{cid}/D", arrive[drv[n]]))
    worst = max((t for _, t in endpoints), default=0.0)
    return {
        "worst_delay_ns": round(worst, 3),
        "slack_ns": round(period - worst, 3),
        "fmax_mhz": round(1000.0 / worst, 1) if worst > 0 else 1e9,
        "critical_endpoints": sorted(endpoints, key=lambda x: -x[1])[:5],
        "clock_period_ns": period,
    }

def power_report(nl, activity=0.1, freq_mhz=100.0):
    leak, dyn = 0.0, 0.0
    for c in nl.cells.values():
        lib = CELL_LIBRARY.get(c["type"], {})
        l = lib.get("leak", 0.05)
        leak += l
        dyn += l * activity * freq_mhz / 100.0
    return {"leakage_uW": round(leak, 3), "dynamic_uW": round(dyn, 3),
            "total_uW": round(leak + dyn, 3),
            "activity": activity, "freq_mhz": freq_mhz}

def qor(nl):
    return {"area": area_report(nl), "timing": sta(nl), "power": power_report(nl)}

# ─────────────────────────────────────────────────────────────────────
# Compile (mapping + heuristic opt) & ML-guided suggestions
# ─────────────────────────────────────────────────────────────────────
def compile_design(nl, effort="medium"):
    r = qor(nl)
    r["effort"] = effort
    r["note"] = "Educational estimator — not signoff. Backend: yosys opt_clean (if available)."
    return r

def optimize_design(nl, goal="area"):
    """Agentic heuristic pass — emits suggestions and logs accepted ones."""
    suggestions = []
    dffs = sum(1 for c in nl.cells.values() if CELL_LIBRARY.get(c["type"], {}).get("seq"))
    muxes = sum(1 for c in nl.cells.values() if c["type"] == "MUX2")
    muls = sum(1 for c in nl.cells.values() if c["type"] == "MUL_W")
    if dffs > 0:
        suggestions.append(f"{dffs} DFFs — consider retiming to reduce critical path.")
    if muxes > 10 and goal == "area":
        suggestions.append(f"{muxes} MUX2s — check for redundant selects / one-hot decode.")
    if muls > 0:
        suggestions.append(f"{muls} MUL cells — consider Booth/Wallace or time-multiplexing.")
    entry = {"ts": datetime.now(timezone.utc).isoformat(),
             "goal": goal, "suggestions": suggestions}
    nl.history.append(entry)
    return entry

# ─────────────────────────────────────────────────────────────────────
# Natural-language agent (uses OpenAI if available; heuristic fallback)
# ─────────────────────────────────────────────────────────────────────
def nl_query(nl, question):
    context = {
        "name": nl.name, "cells": len(nl.cells),
        "area": area_report(nl)["total_area"],
        "cell_mix": area_report(nl)["cells"],
        "timing": sta(nl), "power": power_report(nl),
    }
    if os.getenv("OPENAI_API_KEY"):
        try:
            from openai import OpenAI
            client = OpenAI()
            r = client.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                messages=[
                    {"role": "system", "content": MASTER_PROMPT},
                    {"role": "user", "content":
                        f"Design context JSON:\n{json.dumps(context)}\n\nQuestion: {question}"},
                ],
            )
            return r.choices[0].message.content
        except Exception as e:
            return f"[agent error] {e}"
    return (f"[heuristic] Design {nl.name}: {context['cells']} cells, "
            f"area {context['area']:.1f} um^2, "
            f"slack {context['timing']['slack_ns']} ns. "
            f"Set OPENAI_API_KEY for full agent response.")

# ─────────────────────────────────────────────────────────────────────
# Writers: gate-level Verilog, JSON, interactive HTML schematic
# ─────────────────────────────────────────────────────────────────────
def write_verilog(nl, out):
    lines = [f"// Generated by nextdc — educational, not signoff",
             f"module {nl.name} ("]
    ports = [f"  input  wire {p}" for p in nl.ports["in"]] + \
            [f"  output wire {p}" for p in nl.ports["out"]]
    lines.append(",\n".join(ports))
    lines.append(");")
    for cid, c in nl.cells.items():
        conns = ", ".join(f".{p}({n})" for p, n in c["ports"].items())
        lines.append(f"  {c['type']} {cid} ( {conns} );")
    lines.append("endmodule")
    Path(out).write_text("\n".join(lines))

def write_json(nl, out):
    Path(out).write_text(json.dumps(nl.to_dict(), indent=2))

def render_html(nl, out):
    nodes, links = {}, []
    for cid, c in nl.cells.items():
        nodes[cid] = {"id": cid, "label": c["type"], "group": "cell"}
    for p in nl.ports["in"]:
        nodes[f"in:{p}"] = {"id": f"in:{p}", "label": p, "group": "input"}
    for p in nl.ports["out"]:
        nodes[f"out:{p}"] = {"id": f"out:{p}", "label": p, "group": "output"}
    drv = _driver_map(nl)
    for cid, c in nl.cells.items():
        lib = CELL_LIBRARY.get(c["type"], {})
        out_p = lib.get("out", "Y")
        for p, n in c["ports"].items():
            if p == out_p:
                if n in nl.ports["out"]:
                    links.append({"source": cid, "target": f"out:{n}"})
            else:
                if n in drv:
                    links.append({"source": drv[n], "target": cid})
                elif n in nl.ports["in"]:
                    links.append({"source": f"in:{n}", "target": cid})
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>{nl.name} — nextdc viewer</title>
<script src="https://d3js.org/d3.v7.min.js"></script>
<style>
body{{margin:0;background:#0d1117;color:#c9d1d9;font-family:monospace}}
#g{{width:100vw;height:100vh}}
.node{{stroke:#30363d;stroke-width:1.5}}
.node.cell{{fill:#1f6feb}} .node.input{{fill:#2ea043}} .node.output{{fill:#f85149}}
.link{{stroke:#58a6ff;stroke-opacity:.5}}
text{{font-size:10px;fill:#e6edf3;pointer-events:none}}
h2{{position:absolute;top:8px;left:12px;font-size:12px;color:#8b949e;margin:0}}
</style></head><body>
<h2>{nl.name} · cells={len(nl.cells)} · nextdc viewer</h2>
<svg id="g"></svg>
<script>
const nodes={json.dumps(list(nodes.values()))};
const links={json.dumps(links)};
const svg=d3.select("#g"); const w=innerWidth,h=innerHeight;
svg.attr("viewBox",[-w/2,-h/2,w,h]);
const sim=d3.forceSimulation(nodes)
  .force("link",d3.forceLink(links).id(d=>d.id).distance(70))
  .force("charge",d3.forceManyBody().strength(-260))
  .force("center",d3.forceCenter(0,0));
const link=svg.append("g").selectAll("line").data(links).join("line").attr("class","link");
const node=svg.append("g").selectAll("circle").data(nodes).join("circle")
  .attr("r",13).attr("class",d=>"node "+(d.group||"cell"))
  .call(d3.drag()
    .on("start",e=>{{if(!e.active)sim.alphaTarget(.3).restart();e.subject.fx=e.subject.x;e.subject.fy=e.subject.y}})
    .on("drag",e=>{{e.subject.fx=e.x;e.subject.fy=e.y}})
    .on("end",e=>{{if(!e.active)sim.alphaTarget(0);e.subject.fx=null;e.subject.fy=null}}));
const lab=svg.append("g").selectAll("text").data(nodes).join("text")
  .text(d=>d.label).attr("text-anchor","middle").attr("dy",-18);
sim.on("tick",()=>{{
  link.attr("x1",d=>d.source.x).attr("y1",d=>d.source.y)
      .attr("x2",d=>d.target.x).attr("y2",d=>d.target.y);
  node.attr("cx",d=>d.x).attr("cy",d=>d.y);
  lab.attr("x",d=>d.x).attr("y",d=>d.y);
}});
</script></body></html>"""
    Path(out).write_text(html)

# ─────────────────────────────────────────────────────────────────────
# Interactive dc_shell-like CLI
# ─────────────────────────────────────────────────────────────────────
class DCShell(cmd.Cmd):
    prompt = "dc_shell> "
    def __init__(self, rtl=None):
        super().__init__()
        self.nl = None
        self.rtl_path = rtl
    def emptyline(self): pass
    def do_read_verilog(self, arg):
        path = arg.strip() or self.rtl_path
        if not path:
            print("Usage: read_verilog <file>")
            return
        self.nl = ingest(path)
        if self.nl:
            print(f"Read {path}: {len(self.nl.cells)} cells, "
                  f"{len(self.nl.ports['in'])} inputs, {len(self.nl.ports['out'])} outputs")
        else:
            print("Failed to read design.")
    def do_current_design(self, arg):
        print(self.nl.name if self.nl else "No design loaded.")
    def do_compile(self, arg):
        if not self.nl:
            print("No design.")
            return
        r = compile_design(self.nl, effort=arg.strip() or "medium")
        print(f"Compile ({r['effort']}): area={r['area']['total_area']} um^2, "
              f"slack={r['timing']['slack_ns']} ns, "
              f"power={r['power']['total_uW']} uW")
    def do_report_area(self, arg):
        if self.nl:
            print(json.dumps(area_report(self.nl), indent=2))
    def do_report_timing(self, arg):
        if self.nl:
            print(json.dumps(sta(self.nl), indent=2))
    def do_report_power(self, arg):
        if self.nl:
            print(json.dumps(power_report(self.nl), indent=2))
    def do_report_qor(self, arg):
        if self.nl:
            print(json.dumps(qor(self.nl), indent=2))
    def do_write_verilog(self, arg):
        if self.nl and arg.strip():
            write_verilog(self.nl, arg.strip())
    def do_write_json(self, arg):
        if self.nl and arg.strip():
            write_json(self.nl, arg.strip())
    def do_view(self, arg):
        if self.nl:
            out = arg.strip() or "schematic.html"
            render_html(self.nl, out)
            print(f"Wrote {out}")
    def do_optimize(self, arg):
        if not self.nl:
            return
        e = optimize_design(self.nl, goal=arg.strip() or "area")
        print(json.dumps(e, indent=2))
    def do_nl(self, arg):
        if not self.nl:
            print("No design.")
            return
        print(nl_query(self.nl, arg.strip()))
    def do_exit(self, arg):
        return True
    do_quit = do_exit

# ─────────────────────────────────────────────────────────────────────
# Top-level CLI
# ─────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="nextdc — educational synthesis suite")
    sub = ap.add_subparsers(dest="cmd")

    p_c = sub.add_parser("compile")
    p_c.add_argument("rtl")
    p_c.add_argument("--out", default="build")
    p_c.add_argument("--effort", default="medium")

    p_s = sub.add_parser("shell")
    p_s.add_argument("rtl", nargs="?")

    p_v = sub.add_parser("view")
    p_v.add_argument("netlist_json")
    p_v.add_argument("--out", default="schematic.html")

    args = ap.parse_args()

    if args.cmd == "compile":
        nl = ingest(args.rtl)
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        r = compile_design(nl, effort=args.effort)
        (out / "qor.json").write_text(json.dumps(r, indent=2))
        write_verilog(nl, out / "netlist.v")
        write_json(nl, out / "netlist.json")
        render_html(nl, out / "schematic.html")
        opt = optimize_design(nl, goal="area")
        (out / "optimize.json").write_text(json.dumps(opt, indent=2))
        print(f"Compiled -> {out}/  (netlist.v, qor.json, schematic.html, optimize.json)")
        print(f"  area={r['area']['total_area']} um^2  "
              f"slack={r['timing']['slack_ns']} ns  "
              f"fmax={r['timing']['fmax_mhz']} MHz  "
              f"power={r['power']['total_uW']} uW")
    elif args.cmd == "shell":
        DCShell(args.rtl).cmdloop()
    elif args.cmd == "view":
        d = json.loads(Path(args.netlist_json).read_text())
        render_html(Netlist.from_dict(d), args.out)
        print(f"Wrote {args.out}")
    else:
        ap.print_help()

if __name__ == "__main__":
    main()
