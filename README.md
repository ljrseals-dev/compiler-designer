# Educational RTL / FPGA Synthesizer Publisher

**Original educational multi-agent scaffold** for generating and publishing simple CPU / RTL / audio-synthesizer designs.

> **This is NOT Synopsys Design Compiler, Design Analyzer, or any commercial EDA tool.**  
> It is a lightweight Python content-generation + open-source verification pipeline intended for learning and original educational material only.

![Educational schematic](docs/synthesizer_schematic.jpg)

## What this package contains

| File / Folder | Purpose |
|---------------|---------|
| `agent_publisher.py` | Fixed, runnable multi-agent publisher (outline → chapter → Verilog → testbench → validation → static site) |
| `src/design.v` | Educational 8-bit DDS-style square-wave synthesizer core |
| `src/tb.v` | Self-checking testbench |
| `site/` | Generated Markdown lesson + validation reports (ready for GitHub Pages / Netlify) |
| `docs/` | Schematic image + reference style screenshot |
| `scripts/run_dry_run.sh` | One-command dry-run |
| `requirements.txt` | Python dependencies |
| `LICENSE` | MIT |

## Quick start

```bash
# 1. Install Python dependency (optional – only needed for real LLM generation)
pip install -r requirements.txt

# 2. Dry-run (no API key required) – regenerates the educational product
python3 agent_publisher.py "Best Educational FPGA Audio Synthesizer" --outdir business --dry-run

# or
./scripts/run_dry_run.sh
```

### Optional real LLM generation
```bash
export OPENAI_API_KEY="sk-..."
python3 agent_publisher.py "FPGA audio synthesizer" --outdir business
```

### Open-source verification tools (recommended)
```bash
# Ubuntu / Debian
sudo apt install iverilog yosys

# Then inside the generated product folder:
iverilog -g2012 -o sim design.v tb.v && vvp sim
yosys -p "read_verilog design.v; hierarchy -top top; proc; opt; check"
```

## Dependencies

**Required**
- Python 3.8+

**Optional (for LLM generation)**
- `openai` package (see `requirements.txt`)

**Optional (for actual simulation / synthesis checks)**
- Icarus Verilog (`iverilog` + `vvp`)
- Yosys

These open-source tools are the correct educational counterparts — **not** commercial Design Compiler / Design Analyzer.

## Design overview (educational synthesizer)

- 8-bit phase accumulator (DDS-style)
- Frequency controlled by `phase_inc[7:0]`
- Square-wave output from MSB
- Asynchronous active-low reset + enable
- Fully synthesizable educational RTL

```verilog
always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
        phase     <= 8'd0;
        audio_out <= 1'b0;
    end else if (enable) begin
        phase     <= phase + phase_inc;
        audio_out <= phase[7];
    end else begin
        audio_out <= 1'b0;
    end
end
```

## Important boundaries

- Produces **original educational content only**.
- Never claims equivalence to commercial EDA tools (Synopsys, Cadence, Siemens, etc.).
- Clearly marks designs as simplified learning examples, not production ASIC/FPGA sign-off.
- For real work use open-source tools (Yosys, Icarus, Verilator, cocotb, OpenROAD, nextpnr) or properly licensed commercial tools.

## License

MIT – see [LICENSE](LICENSE).  
All educational content in this repository is original.
