# NextDC-Agent Architecture

## High-Level Flow

```
RTL (.v) ──► Elaborator ──► ModuleInfo
                │
                ▼
          QoR Estimator ──► area / WNS / Fmax / power
                │
                ▼
           Optimizer ──► list of proposed passes
                │
                ▼
        Output Contract (JSON)
```

## Components

| Module            | Responsibility                                      |
|-------------------|-----------------------------------------------------|
| `elaborator.py`   | Lightweight structural parse of Verilog             |
| `qor_estimator.py`| Analytic FO4-based area/timing/power models         |
| `optimizer.py`    | Heuristic optimization suggestions                  |
| `output_contract.py` | Strict JSON schema for every agent reply         |
| `nextdc_agent.py` | CLI + single-pass agentic loop                      |

## Design Principles

1. **Never invent tool output** – if Yosys/OpenROAD is not present, stay analytic.
2. **Explicit confidence** – every number carries a confidence label.
3. **Educational first** – all examples are textbook-level and original.
4. **Licensing safe** – no proprietary libraries or manuals are copied.

## Future Extensions (planned)

- Yosys integration for real technology mapping
- OpenROAD for place-and-route QoR
- Interactive schematic generation (HTML/SVG)
- Agentic multi-pass optimization with accept/reject log
- ML-guided pass prioritization
