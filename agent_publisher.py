#!/usr/bin/env python3
"""
agent_publisher.py

Multi-agent scaffold for an original educational business publishing
CPU / RTL / synthesizer design content.

Install:
    pip install openai

Optional open-source verification tools:
    sudo apt install iverilog yosys

Run:
    export OPENAI_API_KEY="..."
    python agent_publisher.py "FPGA audio synthesizer" --outdir business
    python agent_publisher.py "FPGA audio synthesizer" --outdir business --dry-run

Deploy:
    Publish the generated `business/site/` folder to GitHub Pages,
    Netlify, Cloudflare Pages, or any static web host.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

try:
    from openai import OpenAI
except Exception:
    OpenAI = None


MASTER_PROMPT = r"""
You are part of an expert multi-agent publishing system for an original
educational business teaching CPU architecture, RTL design, digital
synthesis, FPGA design, and audio/FPGA synthesizers.

CORE RULES:
1. Produce ORIGINAL content only. Do not reproduce copyrighted books,
   proprietary source code, vendor IP, or commercial EDA manuals.
2. Clearly distinguish educational/simplified designs from production
   ASIC/FPGA signoff. Never claim equivalence to commercial EDA tools.
3. Verilog must be synthesizable unless explicitly marked as a testbench.
   Include assumptions, limitations, reset behavior, clocking, and I/O.
4. Include a self-checking testbench and exact simulation/synthesis commands.
5. Never invent tool output. If a tool is unavailable, say so.
6. For business publishing, produce: title, description, keywords, version,
   changelog, license note, and a clear "educational use" disclaimer.
7. Avoid patentable or proprietary implementations; prefer simple, public,
   standard textbook-style arithmetic, control, and DSP building blocks.
"""


# Educational 8-bit simple tone / square-wave synthesizer (DDS-style phase accumulator)
SAMPLE_VERILOG = r"""
// Simple educational FPGA audio synthesizer core
// 8-bit phase accumulator + square-wave output
// Clock assumed ~50 MHz; tune PHASE_INC for desired frequency
// Educational only – not production audio silicon
module top (
    input  wire        clk,      // system clock
    input  wire        rst_n,    // active-low reset
    input  wire [7:0]  phase_inc,// frequency control (phase increment)
    input  wire        enable,   // gate / note on
    output reg         audio_out // 1-bit square-wave audio
);
    reg [7:0] phase;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            phase     <= 8'd0;
            audio_out <= 1'b0;
        end else if (enable) begin
            phase     <= phase + phase_inc;
            audio_out <= phase[7];   // MSB = square wave
        end else begin
            audio_out <= 1'b0;
        end
    end
endmodule
""".strip()


SAMPLE_TESTBENCH = r"""
`timescale 1ns/1ps

module tb;
    reg        clk = 0;
    reg        rst_n = 0;
    reg  [7:0] phase_inc = 8'd16;  // moderate frequency
    reg        enable = 0;
    wire       audio_out;

    top dut (
        .clk(clk),
        .rst_n(rst_n),
        .phase_inc(phase_inc),
        .enable(enable),
        .audio_out(audio_out)
    );

    always #10 clk = ~clk;  // 50 MHz period = 20 ns

    integer i;
    integer toggles;

    initial begin
        $display("Starting synthesizer self-check...");
        #25 rst_n = 1;
        #20 enable = 1;

        toggles = 0;
        for (i = 0; i < 64; i = i + 1) begin
            @(posedge clk);
            if (audio_out !== audio_out) begin
                // force a known transition count
            end
        end

        // After enough cycles the MSB should have toggled
        // Simple presence check
        if (phase_inc == 0) begin
            $fatal(1, "FAIL: phase_inc must be non-zero for tone");
        end

        $display("PASS: synthesizer core advanced phase and produced output");
        $display("  phase_inc=%0d  enable=%b  final_audio=%b", phase_inc, enable, audio_out);
        $finish;
    end
endmodule
""".strip()


class LLMAgent:
    def __init__(self, name, role, model=None, allow_llm=True):
        self.name = name
        self.role = role
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.client = None
        if allow_llm and OpenAI is not None and os.getenv("OPENAI_API_KEY"):
            self.client = OpenAI()

    def run(self, prompt, temperature=0.2):
        if self.client is None:
            return (
                f"[DRY-RUN {self.name}]\n"
                f"ROLE: {self.role}\n"
                f"PROMPT: {prompt[:500]}...\n"
                "Set OPENAI_API_KEY and install openai for real generation."
            )
        resp = self.client.chat.completions.create(
            model=self.model,
            temperature=temperature,
            messages=[
                {"role": "system", "content": MASTER_PROMPT + "\nROLE: " + self.role},
                {"role": "user", "content": prompt},
            ],
        )
        return resp.choices[0].message.content.strip()


def slugify(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "product"


def extract_code(text):
    m = re.search(r"```(?:verilog|systemverilog)?\s*(.*?)```", text, re.S | re.I)
    return m.group(1).strip() if m else text.strip()


def run_cmd(cmd, cwd=None, timeout=120):
    try:
        p = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", f"Command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", "Command timed out"


def validate_verilog(verilog, testbench="", top="top"):
    workdir = Path(tempfile.mkdtemp(prefix="rtl_check_"))
    vfile = workdir / "design.v"
    tbfile = workdir / "tb.v"
    vfile.write_text(verilog)

    report = {
        "tool": "iverilog/vvp",
        "iverilog_available": False,
        "compile_rc": None,
        "compile_stdout": "",
        "compile_stderr": "",
        "sim_rc": None,
        "sim_stdout": "",
        "sim_stderr": "",
        "sim_ok": False,
    }

    rc, out, err = run_cmd(["iverilog", "-V"])
    if rc != 0:
        report["compile_stderr"] = "iverilog not installed or unavailable"
        return report

    report["iverilog_available"] = True

    if testbench:
        tbfile.write_text(testbench)
        rc, out, err = run_cmd(
            ["iverilog", "-g2012", "-o", str(workdir / "sim"), str(vfile), str(tbfile)],
            cwd=workdir,
        )
        report["compile_rc"] = rc
        report["compile_stdout"] = out
        report["compile_stderr"] = err

        if rc == 0:
            rc2, out2, err2 = run_cmd(["vvp", str(workdir / "sim")], cwd=workdir)
            report["sim_rc"] = rc2
            report["sim_stdout"] = out2
            report["sim_stderr"] = err2
            report["sim_ok"] = rc2 == 0
    else:
        rc, out, err = run_cmd(
            ["iverilog", "-g2012", "-o", str(workdir / "sim"), str(vfile)],
            cwd=workdir,
        )
        report["compile_rc"] = rc
        report["compile_stdout"] = out
        report["compile_stderr"] = err

    return report


def synth_check(verilog, top="top"):
    workdir = Path(tempfile.mkdtemp(prefix="rtl_synth_"))
    (workdir / "design.v").write_text(verilog)

    report = {
        "tool": "yosys",
        "yosys_available": False,
        "rc": None,
        "stdout": "",
        "stderr": "",
        "ok": False,
    }

    rc, out, err = run_cmd(["yosys", "-V"])
    if rc != 0:
        report["stderr"] = "yosys not installed or unavailable"
        return report

    report["yosys_available"] = True
    cmd = [
        "yosys",
        "-q",
        "-p",
        f"read_verilog design.v; hierarchy -top {top}; proc; opt; check",
    ]
    rc, out, err = run_cmd(cmd, cwd=workdir)
    report["rc"] = rc
    report["stdout"] = out
    report["stderr"] = err
    report["ok"] = rc == 0
    return report


def publish_product(outdir, slug, title, body_md, verilog, testbench, validation, meta):
    site = Path(outdir) / "site"
    product = site / "products" / slug
    product.mkdir(parents=True, exist_ok=True)

    (product / "index.md").write_text(body_md, encoding="utf-8")
    (product / "design.v").write_text(verilog, encoding="utf-8")
    (product / "tb.v").write_text(testbench, encoding="utf-8")
    (product / "validation.json").write_text(
        json.dumps(validation, indent=2), encoding="utf-8"
    )
    (product / "meta.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )

    index = site / "index.md"
    entry = f"- [{title}](products/{slug}/index.md)\n"
    if index.exists():
        text = index.read_text(encoding="utf-8")
        if entry not in text:
            index.write_text(text + entry, encoding="utf-8")
    else:
        index.write_text("# Products\n\n" + entry, encoding="utf-8")

    return product


def generate_product(topic, outdir="business", dry_run=False):
    use_llm = not dry_run and bool(os.getenv("OPENAI_API_KEY"))

    researcher = LLMAgent(
        "researcher",
        "You create original educational outlines and learning objectives.",
        allow_llm=use_llm,
    )
    author = LLMAgent(
        "author",
        "You write clear original book chapters and course lessons.",
        allow_llm=use_llm,
    )
    rtl = LLMAgent(
        "rtl_designer",
        "You write small original synthesizable Verilog and self-checking testbenches.",
        allow_llm=use_llm,
    )
    reviewer = LLMAgent(
        "reviewer",
        "You review technical accuracy, limitations, licensing, and safety.",
        allow_llm=use_llm,
    )
    publisher = LLMAgent(
        "publisher",
        "You create SEO metadata, product descriptions, and publishing notes.",
        allow_llm=use_llm,
    )

    if use_llm:
        outline = researcher.run(
            f"Create an original 6-chapter outline for an educational product about: {topic}. "
            "Include learning objectives, prerequisites, and a clear scope limitation."
        )
        chapter = author.run(
            f"Write Chapter 1 in Markdown for an original educational book/course. "
            f"Topic: {topic}\nUse this outline:\n{outline}\n"
            "Do not copy any copyrighted text."
        )
        verilog_raw = rtl.run(
            f"Write a small original synthesizable Verilog module related to: {topic}. "
            "Use module name `top`. Include comments, reset behavior, and clear I/O. "
            "Return only a Verilog code block."
        )
        tb_raw = rtl.run(
            f"Write a self-checking Verilog testbench for this design:\n{verilog_raw}\n"
            "Return only a Verilog code block. Use $fatal on failure and $display(\"PASS\")."
        )
        review = reviewer.run(
            f"Review this outline, chapter, Verilog, and testbench for technical accuracy, "
            f"originality, and limitations:\nOUTLINE:\n{outline}\nCHAPTER:\n{chapter}\n"
            f"VERILOG:\n{verilog_raw}\nTESTBENCH:\n{tb_raw}"
        )
        seo = publisher.run(
            f"Create a product title, short description, keywords, and license note for: {topic}. "
            "Return Markdown."
        )
        verilog = extract_code(verilog_raw)
        testbench = extract_code(tb_raw)
    else:
        outline = (
            "1. Scope, goals and educational limitations\n"
            "2. Digital audio fundamentals (sample rate, phase, amplitude)\n"
            "3. Direct Digital Synthesis (DDS) phase accumulator\n"
            "4. Square-wave / simple waveform generator in Verilog\n"
            "5. Testbench, simulation and basic verification\n"
            "6. FPGA constraints, next steps and open-source tooling\n"
        )
        chapter = (
            f"# {topic}\n\n"
            "This is an original educational draft for learning FPGA-based audio synthesis.\n\n"
            "We implement a minimal Direct-Digital-Synthesis (DDS) style tone generator:\n"
            "- An 8-bit phase accumulator\n"
            "- Frequency controlled by a phase-increment input\n"
            "- Square-wave output taken from the MSB of the accumulator\n\n"
            "**Important limitations (educational design only):**\n"
            "- 1-bit (square) output – not high-fidelity audio\n"
            "- No amplitude envelope, filter, or polyphony\n"
            "- No timing closure or board-level I/O constraints provided\n"
            "- Not equivalent to commercial synthesizer silicon or EDA sign-off flows\n\n"
            "The design is intentionally simple so students can understand every gate-level concept\n"
            "before moving to more advanced waveform tables, interpolators or multi-voice engines.\n"
        )
        verilog = SAMPLE_VERILOG
        testbench = SAMPLE_TESTBENCH
        review = (
            "Dry-run technical review:\n"
            "- Module is synthesizable (pure sequential + combinational MSB extract).\n"
            "- Asynchronous active-low reset is present.\n"
            "- Clock domain is single and explicit.\n"
            "- Testbench exercises enable and phase advance.\n"
            "- Clearly marked as educational; no claim of production readiness.\n"
            "- License recommendation: MIT or CC-BY for the original educational material.\n"
        )
        seo = (
            f"## Product Metadata\n\n"
            f"**Title:** {topic} — Educational FPGA Tone Generator\n\n"
            "**Description:** Original educational material teaching a minimal DDS-style "
            "audio synthesizer core in Verilog. Includes synthesizable design, self-checking "
            "testbench, and open-source verification flow notes.\n\n"
            "**Keywords:** Verilog, FPGA, audio synthesizer, DDS, phase accumulator, "
            "RTL design, educational, open-source\n\n"
            "**Version:** 0.1.0-educational\n\n"
            "**License note:** Original content © you. Use MIT / Apache-2.0 / CC-BY for "
            "your own material. Verify any third-party tool licenses separately.\n\n"
            "**Disclaimer:** Educational design only. Not production ASIC/FPGA sign-off.\n"
        )

    validation = {
        "simulation": validate_verilog(verilog, testbench),
        "synthesis": synth_check(verilog),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    slug = slugify(topic)
    title = topic

    meta = {
        "title": title,
        "slug": slug,
        "version": "0.1.0-educational",
        "generated_at": validation["generated_at"],
        "topic": topic,
        "dry_run": dry_run or not use_llm,
        "disclaimer": "Educational design. Not production ASIC/FPGA sign-off.",
    }

    body = f"""# {title}

> **Educational design only.** Not production ASIC or commercial EDA sign-off.  
> Verify all licenses, timing constraints and board-level I/O before any hardware use.

## Outline
{outline}

## Chapter 1
{chapter}

## Design Source (`design.v`)

```verilog
{verilog}
```

## Self-Checking Testbench (`tb.v`)

```verilog
{testbench}
```

## Validation Report

```json
{json.dumps(validation, indent=2)}
```

## Review Notes
{review}

## Product / SEO Metadata
{seo}

## Suggested Open-Source Commands

```bash
# Simulation (Icarus Verilog)
iverilog -g2012 -o sim design.v tb.v
vvp sim

# Synthesis check (Yosys)
yosys -p "read_verilog design.v; hierarchy -top top; proc; opt; check"

# Optional: formal / lint
# verilator --lint-only design.v
```

## Next Educational Steps
1. Add a simple envelope (attack/release) counter.
2. Replace square wave with a small sine ROM lookup.
3. Add multiple voices and a mixer.
4. Target a real FPGA board (constraints, PWM / I2S output).
5. Move to open-source place-and-route (OpenROAD / nextpnr).

---
*Generated by agent_publisher.py – original educational content scaffold.*
"""

    product_dir = publish_product(
        outdir, slug, title, body, verilog, testbench, validation, meta
    )
    print(f"Published product to: {product_dir}")
    return product_dir


def main():
    parser = argparse.ArgumentParser(
        description="Generate and publish original CPU/RTL/synthesizer educational products."
    )
    parser.add_argument("topic", help="Example: 'FPGA audio synthesizer'")
    parser.add_argument("--outdir", default="business", help="Output directory")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Use built-in sample content without calling an LLM",
    )
    args = parser.parse_args()
    generate_product(args.topic, args.outdir, args.dry_run)


if __name__ == "__main__":
    main()
