# NextDC-Agent

**AI Co-Pilot for Next-Generation Design Compiler / Design Analyzer EDA Tools**

NextDC-Agent is an original, educational, agentic synthesis assistant.  
It helps engineers and students **understand, optimize, and visualize** RTL-to-gate design flows.

> **Not Synopsys. Not Cadence. Not Siemens.**  
> This is an independent, textbook-level educational project.  
> All designs are labeled **"not production signoff"**.

## Mission

Given:
- Verilog RTL
- Technology library (open or standard-cell abstract)
- Timing / area / power constraints

NextDC-Agent will:

1. Explain the design structure in plain language
2. Propose concrete, justifiable optimizations (retiming, pipelining, resource sharing, constant folding, clock gating, state re-encoding)
3. Estimate QoR (area, WNS, Fmax, leakage, dynamic power) with explicit confidence and assumptions
4. Emit SDC-style constraints, testbench checks, and a QoR summary
5. Never invent tool output — if a backend (Yosys / Icarus / OpenROAD) is unavailable, it falls back to analytic estimation
6. Respect licensing — never copies proprietary cell libraries or foundry PDKs

## Output Contract

Every response follows this JSON shape:

```json
{
  "diagnosis": "<1–3 sentences>",
  "actions": [{"pass": "...", "target": "...", "expected_gain": "..."}],
  "qor": {
    "area_um2": ...,
    "wns_ns": ...,
    "fmax_mhz": ...,
    "leak_uW": ...,
    "dyn_uW": ...
  },
  "confidence": "low|medium|high",
  "artifacts": ["netlist.v", "qor.json", "schematic.html", "notes.md"],
  "caveats": ["..."]
}
```

## Quick Start

```bash
# Clone or unzip this repository
cd NextDC-Agent

# Optional Python helpers
pip install -r requirements.txt

# Analytic agent (no external tools required)
python -m src.nextdc_agent --rtl examples/counter.v --period 5.0 --json

# Full educational synthesis flow (Yosys auto-detected if present)
python -m src.nextdc compile examples/counter.v --out build/

# Interactive dc_shell-like CLI
python -m src.nextdc shell examples/counter.v

# Multi-agent educational product publisher (dry-run)
python scripts/agent_publisher.py "8-bit accumulator CPU" --outdir business --dry-run
```

## Repository Layout

```
NextDC-Agent/
├── README.md
├── LICENSE                 # MIT
├── requirements.txt
├── src/
│   ├── __init__.py
│   ├── nextdc_agent.py     # Lightweight analytic agent + output contract
│   ├── elaborator.py       # RTL structure extraction
│   ├── optimizer.py        # Heuristic optimization proposals
│   ├── qor_estimator.py    # Analytic FO4 area/timing/power models
│   ├── output_contract.py  # Strict JSON response schema
│   └── nextdc.py           # Full educational synthesis suite
│                           #   (Yosys ingest, STA, power, schematic, shell)
├── examples/
│   ├── counter.v
│   ├── counter.sdc
│   ├── simple.lib          # Abstract educational cell library
│   └── fsm_example.v
├── docs/
│   ├── architecture.md
│   └── estimation_assumptions.md
├── tests/
│   └── test_basic.py
└── scripts/
    ├── run_example.sh
    └── agent_publisher.py  # Multi-agent educational content publisher
```

## Domain Knowledge Applied

- RTL elaboration: multi-bit arithmetic, FSM extraction, reset strategy
- Tech mapping trade-offs: NAND/NOR-only vs AOI/OAI, XOR cost, MUX trees
- STA: topological longest-path, setup/hold, false/multicycle paths, clock skew, PVT corners
- Power: α·C·V²·f dynamic, subthreshold + gate leakage, clock gating, operand isolation, multi-Vt
- DFT hooks: scan chains, MBIST, JTAG TAP (mentioned, not invented)

## Safety & Ethics

- Refuse to reproduce copyrighted EDA source or proprietary libraries
- Refuse malware, side-channel attacks, or weaponizable hardware
- All educational designs labeled **"not production signoff"**
- Never claim physical verification (DRC/LVS) unless it actually ran

## Optional Backends

| Tool       | Purpose                          | Auto-detected |
|------------|----------------------------------|---------------|
| Yosys      | RTL → JSON netlist               | Yes           |
| Icarus     | Simulation smoke check           | Yes           |
| OpenAI API | Natural-language co-pilot        | Via env var   |

## License

MIT License – see [LICENSE](LICENSE).

## Disclaimer

This project is for **education and research only**.  
It is **not** a production sign-off tool.  
All QoR numbers are analytic estimates unless a real backend (Yosys/OpenROAD) is explicitly connected and run.
