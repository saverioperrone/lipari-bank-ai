#!/usr/bin/env python3
"""
code-review-suite.py — Orchestrator per 4 subagent Claude in parallelo.

Ogni subagent rivede il diff corrente del LipariBank Spring Boot secondo il
proprio dominio (banking, security, performance, REST contract) e restituisce
un array JSON di findings. Lo script unifica i risultati in un report Markdown.

Utilizzo:
    python scripts/code-review-suite.py              # diff da stdin o cwd
    python scripts/code-review-suite.py diff.patch   # diff da file
    git diff HEAD~1 | python scripts/code-review-suite.py
"""

import asyncio
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from claude_agent_sdk import query, ClaudeAgentOptions

# ---------------------------------------------------------------------------
# Costanti — aggiornare qui, non inline nel codice
# ---------------------------------------------------------------------------

TOKEN_BUDGET: int = 200_000
TIME_BUDGET_SECONDS: float = 600.0
COST_BUDGET_USD: float = 5.0

# Sonnet 4.6: $3/M input + $15/M output — media $9/M come approssimazione
COST_PER_MILLION_TOKENS: float = 9.0

MAX_TURNS: int = 15
ALLOWED_TOOLS: list[str] = ["Read", "Grep", "Glob"]
PERMISSION_MODE: str = "acceptEdits"

SEVERITY_ORDER: list[str] = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]

SUBAGENTS: list[dict[str, str]] = [
    {
        "name": "code-reviewer-banking-domain",
        "description": (
            "Reviewer dominio banking: transactional consistency, idempotency, "
            "BigDecimal per importi, BCrypt, JWT, audit trail con correlationId, "
            "N+1 query, AI anti-pattern."
        ),
    },
    {
        "name": "security-reviewer",
        "description": (
            "Reviewer OWASP Top 10: hardcoded secrets, IDOR / broken access control, "
            "sensitive data exposure, error enumeration, security misconfiguration, "
            "JWT weaknesses, injection, rate limiting mancante."
        ),
    },
    {
        "name": "performance-reviewer",
        "description": (
            "Reviewer performance: N+1 query, missing index, findAll senza paginazione, "
            "blocking I/O dentro @Transactional, readOnly=true mancante, HikariCP non "
            "configurato, loop di save() vs saveAll(), Clock injection."
        ),
    },
    {
        "name": "rest-contract-reviewer",
        "description": (
            "Reviewer contratto REST: request DTO + Bean Validation, entity JPA esposta "
            "come response, status code semantici (404/422 vs 400), RFC 7807 "
            "ProblemDetail, Idempotency-Key, paginazione, versioning, OpenAPI annotations."
        ),
    },
]

PROMPT_TEMPLATE: str = """\
Correlation-ID: {correlation_id}
Subagent role: {description}

Review the following diff (or the current working directory if no diff is provided).
Apply every check defined in your system prompt to each file touched by the changes.
Read the files before judging — do not report findings based only on Grep matches.

{pr_diff}

Output ONLY a JSON array of findings, with no prose before or after it.
Each element must contain at minimum:
  - "severity": "CRITICAL" | "HIGH" | "MEDIUM" | "LOW"
  - "file": "<repo-relative path>"
  - "line": <int or null>
  - "description": "<one-sentence description of the issue>"
  - "fix": "<recommended fix, as a string or object>"

If no findings are found, output an empty array: []
"""

# ---------------------------------------------------------------------------
# Tolerant JSON parser — estrae il primo array JSON ben formato dalla response
# ---------------------------------------------------------------------------


def extract_json_array(text: str) -> list[dict]:
    """
    Trova il primo array JSON valido dentro `text`, tracciando la nidificazione
    e lo stato di stringa per individuare la parentesi di chiusura corretta.
    Restituisce una lista vuota se non viene trovato nessun array valido.
    """
    start = text.find("[")
    if start == -1:
        return []

    depth = 0
    in_string = False
    escape_next = False

    for i, ch in enumerate(text[start:], start=start):
        if escape_next:
            escape_next = False
            continue
        if ch == "\\" and in_string:
            escape_next = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(text[start : i + 1])
                    if isinstance(parsed, list):
                        return parsed
                except json.JSONDecodeError:
                    # Parentesi chiusa ma JSON malformato: cerca il prossimo '['
                    next_start = text.find("[", i + 1)
                    if next_start == -1:
                        return []
                    return extract_json_array(text[next_start:])

    return []


# ---------------------------------------------------------------------------
# Subagent runner
# ---------------------------------------------------------------------------


async def run_subagent(
    name: str,
    description: str,
    pr_diff: str,
    correlation_id: str,
) -> dict[str, Any]:
    """
    Invoca il subagent `name` tramite query + ClaudeAgentOptions e restituisce:
      name, description, findings, raw_text, tokens_used, error
    Non propaga mai eccezioni — gli errori sono catturati e restituiti nel campo error.
    """
    prompt = PROMPT_TEMPLATE.format(
        correlation_id=correlation_id,
        description=description,
        pr_diff=pr_diff or "(no diff provided — review files in current working directory)",
    )

    raw_chunks: list[str] = []
    tokens_used: int = 0

    try:
        async for message in query(
            prompt=prompt,
            options=ClaudeAgentOptions(
                cwd=os.getcwd(),
                allowed_tools=ALLOWED_TOOLS,
                permission_mode=PERMISSION_MODE,
                max_turns=MAX_TURNS,
                agents={name: {}},
            ),
        ):
            content = getattr(message, "content", None)
            if isinstance(content, list):
                for block in content:
                    if hasattr(block, "text"):
                        raw_chunks.append(block.text)
            elif hasattr(message, "text"):
                raw_chunks.append(message.text)

            usage = getattr(message, "usage", None)
            if usage is not None:
                tokens_used += getattr(usage, "input_tokens", 0) + getattr(
                    usage, "output_tokens", 0
                )

        raw_text = "".join(raw_chunks)
        findings = extract_json_array(raw_text)

        return {
            "name": name,
            "description": description,
            "findings": findings,
            "raw_text": raw_text,
            "tokens_used": tokens_used,
            "error": None,
        }

    except Exception as exc:  # noqa: BLE001
        return {
            "name": name,
            "description": description,
            "findings": [],
            "raw_text": "",
            "tokens_used": tokens_used,
            "error": f"{type(exc).__name__}: {exc}",
        }


# ---------------------------------------------------------------------------
# Report synthesizer
# ---------------------------------------------------------------------------


def _severity_rank(finding: dict) -> int:
    sev = str(finding.get("severity", "LOW")).upper()
    return SEVERITY_ORDER.index(sev) if sev in SEVERITY_ORDER else len(SEVERITY_ORDER)


def _fix_as_str(fix: Any) -> str:
    if isinstance(fix, dict):
        return fix.get("approach") or fix.get("example") or json.dumps(fix)
    return str(fix) if fix else ""


def synthesize_report(
    results: list[dict],
    correlation_id: str,
    total_tokens: int,
    cost_usd: float,
    elapsed_seconds: float,
) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines: list[str] = [
        f"# Code Review Suite — Run {correlation_id}",
        "",
        f"**Date:** {ts}  ",
        f"**Tokens used:** {total_tokens:,}  ",
        f"**Estimated cost:** ${cost_usd:.4f}  ",
        f"**Elapsed:** {elapsed_seconds:.1f}s",
        "",
        "---",
        "",
    ]

    severity_totals: dict[str, int] = {s: 0 for s in SEVERITY_ORDER}

    for result in results:
        lines.append(f"## {result['name']}")
        lines.append("")
        lines.append(f"_{result['description']}_")
        lines.append("")

        if result.get("error"):
            lines.append(f"> **ERROR:** {result['error']}")
            lines.append("")
            continue

        findings = sorted(result.get("findings", []), key=_severity_rank)

        if not findings:
            lines.append("No findings.")
            lines.append("")
            continue

        for f in findings:
            sev = str(f.get("severity", "LOW")).upper()
            file_ref = f.get("file", "unknown")
            line_ref = f.get("line")
            file_line = f"{file_ref}:{line_ref}" if line_ref else file_ref
            desc = f.get("description") or f.get("title") or ""
            fix = _fix_as_str(f.get("fix", ""))

            lines.append(f"- **[{sev}]** `{file_line}` — {desc}")
            if fix:
                lines.append(f"  - _Fix:_ {fix}")

            if sev in severity_totals:
                severity_totals[sev] += 1

        lines.append("")

    total_findings = sum(severity_totals.values())

    lines += [
        "---",
        "",
        "## Summary",
        "",
        f"**Total findings:** {total_findings}",
        "",
        "| Severity | Count |",
        "|----------|-------|",
        *[f"| {s} | {severity_totals[s]} |" for s in SEVERITY_ORDER],
        "",
    ]

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Budget checks
# ---------------------------------------------------------------------------


def check_budgets(total_tokens: int, cost_usd: float, elapsed: float) -> None:
    if total_tokens > TOKEN_BUDGET:
        print(
            f"WARNING: token budget exceeded ({total_tokens:,} > {TOKEN_BUDGET:,})",
            file=sys.stderr,
        )
    if elapsed > TIME_BUDGET_SECONDS:
        print(
            f"WARNING: time budget exceeded ({elapsed:.1f}s > {TIME_BUDGET_SECONDS:.0f}s)",
            file=sys.stderr,
        )
    if cost_usd > COST_BUDGET_USD:
        print(
            f"WARNING: cost budget exceeded (${cost_usd:.4f} > ${COST_BUDGET_USD:.2f})",
            file=sys.stderr,
        )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def main() -> None:
    correlation_id = str(uuid.uuid4())

    pr_diff = ""
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8") as fh:
            pr_diff = fh.read()
    elif not sys.stdin.isatty():
        pr_diff = sys.stdin.read()

    print(f"[{correlation_id}] Launching {len(SUBAGENTS)} subagents in parallel…")

    t0 = time.monotonic()

    raw_results = await asyncio.gather(
        *[
            run_subagent(
                name=sub["name"],
                description=sub["description"],
                pr_diff=pr_diff,
                correlation_id=correlation_id,
            )
            for sub in SUBAGENTS
        ],
        return_exceptions=True,
    )

    elapsed = time.monotonic() - t0

    results: list[dict] = []
    for sub, res in zip(SUBAGENTS, raw_results):
        if isinstance(res, Exception):
            results.append(
                {
                    "name": sub["name"],
                    "description": sub["description"],
                    "findings": [],
                    "raw_text": "",
                    "tokens_used": 0,
                    "error": f"{type(res).__name__}: {res}",
                }
            )
        else:
            results.append(res)

    total_tokens = sum(r.get("tokens_used", 0) for r in results)
    cost_usd = (total_tokens / 1_000_000) * COST_PER_MILLION_TOKENS

    check_budgets(total_tokens, cost_usd, elapsed)

    report_md = synthesize_report(
        results=results,
        correlation_id=correlation_id,
        total_tokens=total_tokens,
        cost_usd=cost_usd,
        elapsed_seconds=elapsed,
    )

    output_path = f"review-report-{correlation_id}.md"
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write(report_md)

    total_findings = sum(len(r.get("findings", [])) for r in results)
    errors = [r for r in results if r.get("error")]

    print()
    print(f"=== Review Suite Complete ({elapsed:.1f}s) ===")
    print(f"  Correlation-ID : {correlation_id}")
    print(f"  Subagents      : {len(SUBAGENTS)} launched, {len(errors)} errors")
    print(f"  Findings       : {total_findings}")
    print(f"  Tokens used    : {total_tokens:,}")
    print(f"  Estimated cost : ${cost_usd:.4f}")
    print(f"  Report         : {output_path}")
    print("=" * 60)
    print()
    for r in results:
        badge = "ERROR" if r.get("error") else f"{len(r.get('findings', []))} findings"
        print(f"  {r['name']:<38} {badge}")
    print()

    if errors:
        for e in errors:
            print(f"[ERROR] {e['name']}: {e['error']}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
