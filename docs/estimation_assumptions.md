# QoR Estimation Assumptions

All numbers produced by NextDC-Agent in analytic mode are **educational estimates**.

## Technology Model (default)

| Parameter              | Default Value      | Notes                              |
|------------------------|--------------------|------------------------------------|
| NAND2 area             | 1.0 µm²            | Abstract unit                      |
| DFF area               | 8.0 µm²            | Typical multi-Vt DFF               |
| FO4 inverter delay     | 15 ps              | Rough 28–40 nm class               |
| Setup time             | 40 ps              |                                    |
| Clock-to-Q             | 50 ps              |                                    |
| Leakage per gate       | 5 nW               | Subthreshold + gate                |
| Activity factor (α)    | 0.15               | Average switching                  |
| Supply voltage         | 1.0 V              |                                    |

## Area Model

```
area ≈ (register_bits × DFF_area) + (estimated_combo_gates × NAND2_area)
```

Combo gate count is a crude heuristic based on always-block and assign density.

## Timing Model

```
path_delay ≈ (logic_levels × 1.5 × FO4) + setup + clk→Q
logic_levels ≈ log₂(combo_gates) + 2   (very rough)
WNS = target_period – path_delay
Fmax = 1000 / path_delay
```

## Power Model

```
Dynamic ≈ α · C · V² · f
Leakage ≈ gate_count × leakage_per_gate
```

C is approximated as 2 fF per gate.

## Confidence Levels

| Level   | Meaning                                              |
|---------|------------------------------------------------------|
| low     | Pure heuristic, little structural information        |
| medium  | Structure extracted, still analytic models           |
| high    | Reserved for future real-backend runs                |

## Important Disclaimer

These models are intentionally simple.  
They exist so students can see the *shape* of the numbers and the reasoning,  
not so that the numbers can be used for tape-out.
