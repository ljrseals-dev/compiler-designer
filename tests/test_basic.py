"""
Basic smoke tests for NextDC-Agent.
"""

import sys
from pathlib import Path

# Ensure src is importable
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.elaborator import Elaborator
from src.qor_estimator import QoREstimator
from src.optimizer import Optimizer
from src.output_contract import make_response
from src.nextdc_agent import run_agent


COUNTER_RTL = """
module counter (
    input  wire       clk,
    input  wire       rst,
    input  wire       en,
    output reg  [7:0] count
);
    always @(posedge clk) begin
        if (rst)
            count <= 8'd0;
        else if (en)
            count <= count + 8'd1;
    end
endmodule
"""


def test_elaborator():
    elab = Elaborator()
    info = elab.elaborate(COUNTER_RTL)
    assert info.name == "counter"
    assert len(info.ports) >= 3
    assert "clk" in info.clock_names or any(p.is_clock for p in info.ports)
    print("PASS: elaborator")


def test_qor_estimator():
    elab = Elaborator()
    info = elab.elaborate(COUNTER_RTL)
    est = QoREstimator()
    qor = est.estimate(info)
    assert "area_um2" in qor
    assert "wns_ns" in qor
    assert "fmax_mhz" in qor
    print("PASS: qor_estimator")


def test_optimizer():
    elab = Elaborator()
    info = elab.elaborate(COUNTER_RTL)
    est = QoREstimator()
    qor = est.estimate(info)
    opt = Optimizer()
    actions = opt.propose(info, qor)
    assert isinstance(actions, list)
    assert len(actions) >= 1
    print("PASS: optimizer")


def test_output_contract():
    resp = make_response(
        diagnosis="Test design",
        actions=[{"pass": "clock_gating", "target": "regs", "expected_gain": "20%"}],
        qor={"area_um2": 10.0, "wns_ns": 0.5, "fmax_mhz": 200.0, "leak_uW": 1.0, "dyn_uW": 5.0},
        confidence="medium",
    )
    d = resp.to_dict()
    assert "diagnosis" in d
    assert "actions" in d
    assert d["confidence"] == "medium"
    print("PASS: output_contract")


def test_full_agent():
    resp = run_agent(COUNTER_RTL)
    assert resp.diagnosis
    assert resp.qor is not None
    print("PASS: full agent")


if __name__ == "__main__":
    test_elaborator()
    test_qor_estimator()
    test_optimizer()
    test_output_contract()
    test_full_agent()
    print("\nAll basic tests passed.")
