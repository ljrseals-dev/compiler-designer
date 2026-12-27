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
    python scripts/agent_publisher.py "8-bit accumulator CPU" --outdir business
    python scripts/agent_publisher.py "FPGA audio synthesizer" --outdir business --dry-run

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


SAMPLE_VERILOG = r"""
module top (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [7:0]  a,
    input  wire [7:0]  b,
    output reg  [8:0]  y
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            y <= 9'd0;
        else
            y <= {1'b0, a} + {1'b0, b};
    end
endmodule
""".strip()


SAMPLE_TESTBENCH = r"""
`timescale 1ns/1ps

module tb;
    reg clk = 0;
    reg rst_n = 0;
    reg [7:0] a = 0;
    reg [7:0] b = 0;
    wire [8:0] y;

    top dut (
        .clk(clk),
        .rst_n(rst_n),
        .a(a),
        .b(b),
        .y(y)
    );

    always #5 clk = ~clk;

    initial begin
        #12 rst_n = 1;
        a = 8'd10;
        b = 8'd20;
        #10;
        if (y !== 9'd30)
            $fatal(1, "FAIL: y=%0d expected 30", y);
        $display("PASS: y=%0d", y);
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
            "1. Scope and limitations\n"
            "2. Digital logic review\n"
            "3. Datapath and control\n"
            "4. Verilog implementation\n"
            "5. Testbench and simulation\n"
            "6. Synthesis and next steps\n"
        )
        chapter = (
            f"# {topic}\n\n"
            "This is a dry-run educational draft. It is a simplified learning design, "
            "not a production ASIC or commercial EDA signoff.\n"
        )
        verilog = SAMPLE_VERILOG
        testbench = SAMPLE_TESTBENCH
        review = (
            "Dry-run review: replace this with a real technical review. "
            "Confirm originality, reset behavior, timing assumptions, and licensing."
        )
        seo = (
            f"Title: {topic} — Educational RTL Design\n\n"
            "Description: Original educational material for learning CPU/RTL/synthesizer design.\n\n"
            "Keywords: Verilog, CPU design, RTL, FPGA, synthesis, education\n\n"
            "License: Use your own original content and verify all third-party licenses."
        )

    validation = {
        "simulation": validate_verilog(verilog, testbench),
        "synthesis": synth_check(verilog),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    slug = slugify(topic)
    title = topic
    body = f"""# {title}

> Educational design. Not production ASIC signoff. Verify all licenses and timing constraints.

## Outline
{outline}

## Chapter
{chapter}

## Design Source
```verilog
{verilog}
```

## Testbench
```verilog
{testbench}
```

## Review
{review}

## SEO / Product Metadata
{seo}

## Validation
```json
{json.dumps(validation, indent=2)}
```
"""

    meta = {
        "title": title,
        "slug": slug,
        "topic": topic,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dry_run": dry_run,
        "license": "Educational use only — original content, not production signoff",
    }

    product_path = publish_product(
        outdir, slug, title, body, verilog, testbench, validation, meta
    )
    print(f"Published product to: {product_path}")
    return product_path


def main():
    parser = argparse.ArgumentParser(description="Educational RTL product publisher")
    parser.add_argument("topic", help="Topic for the educational product")
    parser.add_argument("--outdir", default="business", help="Output directory")
    parser.add_argument("--dry-run", action="store_true", help="Skip LLM calls")
    args = parser.parse_args()
    generate_product(args.topic, outdir=args.outdir, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
