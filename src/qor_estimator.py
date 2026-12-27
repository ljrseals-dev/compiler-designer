"""
Analytic QoR estimator.

All numbers are educational estimates based on textbook assumptions.
They are NOT silicon-accurate and must be labeled as such.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Optional
from .elaborator import ModuleInfo


@dataclass
class TechAssumptions:
    """Simple abstract technology parameters (educational)."""
    gate_area_um2: float = 1.0          # equivalent NAND2 area
    inv_delay_ps: float = 15.0          # FO4 inverter delay
    reg_area_um2: float = 8.0           # typical DFF area
    reg_setup_ps: float = 40.0
    reg_clk_q_ps: float = 50.0
    wire_cap_ff_per_um: float = 0.2
    leakage_nW_per_gate: float = 5.0
    voltage: float = 1.0
    activity_factor: float = 0.15       # average alpha
    clock_freq_mhz: float = 200.0       # target for power calc


class QoREstimator:
    def __init__(self, tech: Optional[TechAssumptions] = None):
        self.tech = tech or TechAssumptions()

    def estimate(self, info: ModuleInfo, target_period_ns: float = 5.0) -> Dict[str, float]:
        """
        Very rough analytic estimates.

        Area model:
          - Each register bit ≈ reg_area
          - Combinational logic approximated from always/assign count
            (highly inaccurate – for illustration only)

        Timing model:
          - Longest path ≈ (logic levels) * FO4 + setup + clk->Q
          - Logic levels guessed from always/assign density

        Power model:
          - Dynamic ≈ α · C · V² · f
          - Leakage ≈ gate_count · leakage_per_gate
        """
        reg_bits = sum(s.width for s in info.regs) + \
                   sum(s.width for s in info.ports if s.is_reg)

        # Crude gate count guess
        combo_gates = max(10, info.always_blocks * 25 + info.assigns * 8 + reg_bits * 2)
        total_gates = combo_gates + reg_bits * 4   # approx DFF transistor equivalent

        area = (reg_bits * self.tech.reg_area_um2) + (combo_gates * self.tech.gate_area_um2)

        # Timing: assume ~log2(gates) logic levels as a wild guess
        import math
        logic_levels = max(3, int(math.log2(combo_gates + 1)) + 2)
        path_delay_ps = (logic_levels * self.tech.inv_delay_ps * 1.5) + \
                        self.tech.reg_setup_ps + self.tech.reg_clk_q_ps
        path_delay_ns = path_delay_ps / 1000.0

        wns = target_period_ns - path_delay_ns
        fmax = 1000.0 / path_delay_ns if path_delay_ns > 0 else 0.0

        # Power (very approximate)
        # Assume average gate capacitance ~ 2 fF
        c_total_fF = total_gates * 2.0
        dyn_uW = (self.tech.activity_factor *
                  c_total_fF * 1e-15 *
                  (self.tech.voltage ** 2) *
                  (self.tech.clock_freq_mhz * 1e6) * 1e6)   # to µW

        leak_uW = (total_gates * self.tech.leakage_nW_per_gate) / 1000.0

        return {
            "area_um2": round(area, 1),
            "wns_ns": round(wns, 3),
            "fmax_mhz": round(fmax, 1),
            "leak_uW": round(leak_uW, 2),
            "dyn_uW": round(dyn_uW, 2),
            # extra debug fields (not part of official contract)
            "_reg_bits": reg_bits,
            "_combo_gates_est": combo_gates,
            "_logic_levels_est": logic_levels,
            "_path_delay_ns": round(path_delay_ns, 3),
        }
