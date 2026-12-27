"""
RTL elaborator – extracts high-level structure from Verilog source.

This is intentionally lightweight and educational.
It does NOT claim full Verilog language coverage.
"""

from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Set


@dataclass
class Signal:
    name: str
    width: int = 1
    direction: str = "internal"   # input / output / inout / internal
    is_reg: bool = False
    is_clock: bool = False
    is_reset: bool = False


@dataclass
class ModuleInfo:
    name: str
    ports: List[Signal] = field(default_factory=list)
    regs: List[Signal] = field(default_factory=list)
    wires: List[Signal] = field(default_factory=list)
    always_blocks: int = 0
    assigns: int = 0
    instances: List[str] = field(default_factory=list)
    has_fsm: bool = False
    clock_names: Set[str] = field(default_factory=set)
    reset_names: Set[str] = field(default_factory=set)


class Elaborator:
    """Very simple structural parser for educational purposes."""

    PORT_RE = re.compile(
        r"(input|output|inout)\s+(?:(reg|wire)\s+)?"
        r"(?:\[(\d+)\s*:\s*(\d+)\]\s*)?(\w+)",
        re.IGNORECASE
    )
    REG_RE = re.compile(
        r"reg\s+(?:\[(\d+)\s*:\s*(\d+)\]\s*)?(\w+)",
        re.IGNORECASE
    )
    MODULE_RE = re.compile(r"module\s+(\w+)", re.IGNORECASE)
    ALWAYS_RE = re.compile(r"always\s*@", re.IGNORECASE)
    ASSIGN_RE = re.compile(r"\bassign\b", re.IGNORECASE)
    INSTANCE_RE = re.compile(r"(\w+)\s+(\w+)\s*\(", re.IGNORECASE)

    def elaborate(self, verilog: str) -> ModuleInfo:
        info = ModuleInfo(name="unknown")

        m = self.MODULE_RE.search(verilog)
        if m:
            info.name = m.group(1)

        # Ports
        for match in self.PORT_RE.finditer(verilog):
            direction, kind, msb, lsb, name = match.groups()
            width = 1
            if msb is not None and lsb is not None:
                width = abs(int(msb) - int(lsb)) + 1
            sig = Signal(
                name=name,
                width=width,
                direction=direction.lower(),
                is_reg=(kind or "").lower() == "reg",
            )
            # Heuristic clock / reset detection
            lname = name.lower()
            if any(c in lname for c in ("clk", "clock")):
                sig.is_clock = True
                info.clock_names.add(name)
            if any(r in lname for r in ("rst", "reset", "nrst", "areset")):
                sig.is_reset = True
                info.reset_names.add(name)
            info.ports.append(sig)

        # Internal regs
        for match in self.REG_RE.finditer(verilog):
            msb, lsb, name = match.groups()
            width = 1
            if msb is not None and lsb is not None:
                width = abs(int(msb) - int(lsb)) + 1
            # Skip if already seen as port
            if any(p.name == name for p in info.ports):
                continue
            info.regs.append(Signal(name=name, width=width, is_reg=True))

        info.always_blocks = len(self.ALWAYS_RE.findall(verilog))
        info.assigns = len(self.ASSIGN_RE.findall(verilog))

        # Crude instance detection (module_name instance_name)
        known_keywords = {"module", "input", "output", "inout", "wire", "reg",
                          "always", "assign", "begin", "end", "if", "else",
                          "case", "default", "posedge", "negedge"}
        for match in self.INSTANCE_RE.finditer(verilog):
            mod, inst = match.groups()
            if mod.lower() not in known_keywords and inst.lower() not in known_keywords:
                info.instances.append(f"{mod} {inst}")

        # Very rough FSM heuristic
        if "case" in verilog.lower() and any(r.is_reg for r in info.regs + info.ports):
            info.has_fsm = True

        return info

    def summarize(self, info: ModuleInfo) -> str:
        lines = [
            f"Module `{info.name}` has {len(info.ports)} ports "
            f"({sum(1 for p in info.ports if p.direction=='input')} inputs, "
            f"{sum(1 for p in info.ports if p.direction=='output')} outputs).",
        ]
        if info.clock_names:
            lines.append(f"Clock domain(s): {', '.join(sorted(info.clock_names))}.")
        if info.reset_names:
            lines.append(f"Reset signal(s): {', '.join(sorted(info.reset_names))}.")
        total_bits = sum(s.width for s in info.regs)
        if total_bits:
            lines.append(f"Contains approximately {total_bits} register bits "
                         f"across {len(info.regs)} signals.")
        if info.has_fsm:
            lines.append("Possible FSM detected (case statement + registers).")
        if info.instances:
            lines.append(f"Instantiates {len(info.instances)} sub-module(s).")
        lines.append(f"{info.always_blocks} always block(s), {info.assigns} continuous assign(s).")
        return " ".join(lines)
