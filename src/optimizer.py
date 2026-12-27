"""
Optimization proposal engine.

Produces concrete, justifiable transforms with expected gains.
All suggestions are educational heuristics – not a real synthesis optimizer.
"""

from __future__ import annotations
from typing import List, Dict
from .elaborator import ModuleInfo


class Optimizer:
    def propose(self, info: ModuleInfo, qor: Dict[str, float]) -> List[Dict[str, str]]:
        actions: List[Dict[str, str]] = []

        reg_bits = qor.get("_reg_bits", 0)
        wns = qor.get("wns_ns", 0.0)
        levels = qor.get("_logic_levels_est", 5)

        # 1. Clock gating opportunity
        if reg_bits > 8:
            actions.append({
                "pass": "clock_gating",
                "target": "high fan-out register banks",
                "expected_gain": "15–30% dynamic power reduction on idle cycles",
            })

        # 2. Retiming / pipelining when timing is tight
        if wns < 0.2:
            actions.append({
                "pass": "retiming",
                "target": "critical combinational cone",
                "expected_gain": f"move ~{levels//2} logic levels across register boundary; "
                                 f"potential +{abs(wns)*0.6:.2f} ns slack",
            })
            if levels > 8:
                actions.append({
                    "pass": "pipelining",
                    "target": "deep combinational path",
                    "expected_gain": "add 1 pipeline stage → roughly double Fmax at cost of latency",
                })

        # 3. Resource sharing for arithmetic
        if info.always_blocks > 2 and reg_bits > 16:
            actions.append({
                "pass": "resource_sharing",
                "target": "multipliers / adders in mutually exclusive branches",
                "expected_gain": "10–25% area reduction if operators are not concurrent",
            })

        # 4. FSM state encoding
        if info.has_fsm:
            actions.append({
                "pass": "state_reencoding",
                "target": "FSM state register",
                "expected_gain": "binary → one-hot may improve timing; gray coding reduces switching",
            })

        # 5. Constant folding / dead-code (always safe to mention)
        actions.append({
            "pass": "constant_folding",
            "target": "entire design",
            "expected_gain": "remove unused logic; typically 2–8% area",
        })

        # 6. Operand isolation
        if reg_bits > 32:
            actions.append({
                "pass": "operand_isolation",
                "target": "arithmetic operators with low enable activity",
                "expected_gain": "reduce dynamic power on rarely used datapaths",
            })

        return actions
