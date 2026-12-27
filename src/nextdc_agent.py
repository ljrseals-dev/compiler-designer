#!/usr/bin/env python3
"""
NextDC-Agent – main entry point.

Educational AI co-pilot for RTL-to-gate flows.
Runs in pure analytic mode when no external synthesis backend is present.
"""

from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from .elaborator import Elaborator
from .qor_estimator import QoREstimator, TechAssumptions
from .optimizer import Optimizer
from .output_contract import make_response, AgentResponse


def run_agent(
    rtl_text: str,
    target_period_ns: float = 5.0,
    clock_freq_mhz: float = 200.0,
) -> AgentResponse:
    """
    Core agentic loop (single pass for now):

    1. Elaborate RTL → structure summary
    2. Estimate QoR analytically
    3. Propose optimizations
    4. Emit strict output contract
    """
    elab = Elaborator()
    info = elab.elaborate(rtl_text)
    diagnosis = elab.summarize(info)

    tech = TechAssumptions(clock_freq_mhz=clock_freq_mhz)
    estimator = QoREstimator(tech)
    qor_raw = estimator.estimate(info, target_period_ns=target_period_ns)

    # Strip internal debug keys for the public contract
    qor_public = {
        k: v for k, v in qor_raw.items() if not k.startswith("_")
    }

    opt = Optimizer()
    actions = opt.propose(info, qor_raw)

    # Confidence is deliberately conservative
    confidence = "medium" if info.always_blocks > 0 else "low"

    caveats = [
        "All QoR numbers are analytic estimates based on textbook FO4 models.",
        "No real synthesis backend (Yosys/OpenROAD) was invoked.",
        "Design is labeled 'not production signoff'.",
        "Area and power numbers assume a generic 1.0 V, ~28–40 nm-class abstract library.",
    ]

    artifacts = [
        "qor.json",
        "notes.md",
    ]

    return make_response(
        diagnosis=diagnosis,
        actions=actions,
        qor=qor_public,
        confidence=confidence,
        artifacts=artifacts,
        caveats=caveats,
    )


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        description="NextDC-Agent – educational RTL synthesis co-pilot"
    )
    parser.add_argument("--rtl", type=Path, required=True, help="Input Verilog RTL file")
    parser.add_argument("--period", type=float, default=5.0, help="Target clock period (ns)")
    parser.add_argument("--freq", type=float, default=200.0, help="Assumed clock frequency (MHz) for power")
    parser.add_argument("--json", action="store_true", help="Emit pure JSON only")
    args = parser.parse_args(argv)

    if not args.rtl.exists():
        print(f"ERROR: RTL file not found: {args.rtl}", file=sys.stderr)
        return 1

    rtl_text = args.rtl.read_text(encoding="utf-8")
    response = run_agent(rtl_text, target_period_ns=args.period, clock_freq_mhz=args.freq)

    if args.json:
        print(response.to_json())
    else:
        print("=== NextDC-Agent Report ===\n")
        print(response.to_json())
        print("\n=== End of Report ===")
        print("\nNOTE: This is an educational analytic estimate, not silicon sign-off.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
