"""Orchestratore code review LipariBank — lancia 4 agenti in parallelo."""

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

from claude_agent_sdk import query, ClaudeAgentOptions


SUBAGENTS = [
    ("code-reviewer-banking-domain", "Review di dominio banking"),
    ("security-reviewer", "OWASP + Spring Security"),
    ("performance-reviewer", "N+1, blocking I/O, pool tuning"),
    ("rest-contract-reviewer", "DTO + status code + OpenAPI"),
]

TOKEN_BUDGET = 200_000
TIME_BUDGET_SECONDS = 600
COST_BUDGET_USD = 5.0
COST_PER_TOKEN = 9 / 1_000_000  # Sonnet 4.6: ~$9/M media input+output


async def run_subagent(name, description, cid):
    print(f"[{cid}] Avvio subagent: {name}")
    findings = []
    tokens = 0
    async for msg in query(
        prompt=f'Sei l\'agente {name}. Rivedi il codice nel progetto e restituisci un array JSON di findings:\n[{{"severity": "...", "file": "...", "line": 0, "description": "...", "fix": "..."}}]',
        options=ClaudeAgentOptions(
            cwd=str(Path(__file__).parent.parent),
            allowed_tools=["Read", "Grep", "Glob"],
        ),
    ):
        if getattr(msg, "type", None) == "assistant" and msg.content:
            text = (
                msg.content
                if isinstance(msg.content, str)
                else "".join(b.text for b in msg.content if hasattr(b, "text"))
            )
            try:
                i, j = text.find("["), text.rfind("]") + 1
                if i >= 0 and j > 0:
                    findings = json.loads(text[i:j])
            except Exception:
                pass
        if hasattr(msg, "usage") and msg.usage:
            tokens += getattr(msg.usage, "total_tokens", 0) or (
                getattr(msg.usage, "input_tokens", 0)
                + getattr(msg.usage, "output_tokens", 0)
            )
    print(f"[{cid}] Completato {name}: {len(findings)} findings, {tokens} token")
    return name, description, findings, tokens


def synthesize_report(results, cid, elapsed, total_tokens, cost):
    lines = [f"# Code Review Suite — Run `{cid}`\n"]
    lines.append(
        f"**Durata**: {elapsed:.1f}s  **Token**: {total_tokens:,}  **Costo**: ${cost:.3f}\n"
    )
    lines.append("---\n")
    severity_count = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for name, description, findings, _ in results:
        lines.append(f"\n## {name}")
        lines.append(f"_{description}_\n")
        if not findings:
            lines.append("Nessun finding.\n")
            continue
        for f in findings:
            sev = f.get("severity", "?")
            severity_count[sev] = severity_count.get(sev, 0) + 1
            lines.append(
                f"- **[{sev}]** `{f.get('file', '?')}:{f.get('line', '?')}` — {f.get('description', '')}"
            )
            lines.append(f"  - Fix: {f.get('fix', '')}")
    lines.append("\n---\n\n## Riepilogo\n")
    for sev, count in severity_count.items():
        lines.append(f"- {sev}: {count}")
    return "\n".join(lines)


async def main():
    cid = str(uuid.uuid4())
    start = time.time()
    print(f"Code Review Suite — Run {cid}")
    print(f"Subagent: {len(SUBAGENTS)}")

    raw = await asyncio.gather(
        *[run_subagent(name, desc, cid) for name, desc in SUBAGENTS],
        return_exceptions=True,
    )

    results = []
    for i, r in enumerate(raw):
        if isinstance(r, Exception):
            print(f"  {SUBAGENTS[i][0]}: ERRORE — {r}")
            results.append((SUBAGENTS[i][0], SUBAGENTS[i][1], [], 0))
        else:
            results.append(r)

    elapsed = time.time() - start
    total_tokens = sum(t for _, _, _, t in results)
    cost = total_tokens * COST_PER_TOKEN

    if total_tokens > TOKEN_BUDGET:
        print(
            f"ATTENZIONE: budget token superato ({total_tokens:,} > {TOKEN_BUDGET:,})"
        )
    if cost > COST_BUDGET_USD:
        print(f"ATTENZIONE: budget costo superato (${cost:.2f} > ${COST_BUDGET_USD})")
    if elapsed > TIME_BUDGET_SECONDS:
        print(
            f"ATTENZIONE: budget tempo superato ({elapsed:.0f}s > {TIME_BUDGET_SECONDS}s)"
        )

    report = synthesize_report(results, cid, elapsed, total_tokens, cost)
    output_path = Path(f"review-report-{cid}.md")
    output_path.write_text(report, encoding="utf-8")
    print(f"\nReport salvato: {output_path}")
    print(f"Totale: {total_tokens:,} token  ${cost:.3f}  {elapsed:.1f}s")


asyncio.run(main())
