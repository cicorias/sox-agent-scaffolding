#!/usr/bin/env python3
"""
SOX Journal Entry Review Agent — Python Harness

Pre-computes statistical tests (Benford's Law, duplicates, outliers, threshold proximity),
then invokes the Claude agent with the system prompt and data context for SOX compliance
review of journal entries.

Usage:
    python sox_journal_review.py \
        --entries journal_entries.csv \
        --coa chart_of_accounts.csv \
        --authority approval_authority.csv \
        --period-start 2026-03-01 \
        --period-end 2026-03-31 \
        --close-date 2026-04-05 \
        --materiality 25000

Dependencies:
    pip install anthropic pandas scipy
"""

import argparse
import json
import math
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import anthropic
import pandas as pd
from scipy import stats

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BENFORD_FIRST = {d: math.log10(1 + 1 / d) for d in range(1, 10)}
BENFORD_SECOND = {
    d: sum(math.log10(1 + 1 / (10 * k + d)) for k in range(1, 10))
    for d in range(0, 10)
}

PROMPT_FILE = Path(__file__).parent / "sox_journal_review_prompt.md"

DEFAULT_MODEL = "claude-sonnet-4-6-20250514"
MAX_CONTEXT_TOKENS = 180_000  # leave headroom below 200k

# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


def load_csv(path: str, label: str) -> pd.DataFrame:
    """Load a CSV file and return a DataFrame, exiting on failure."""
    p = Path(path)
    if not p.exists():
        print(f"ERROR: {label} file not found: {p}", file=sys.stderr)
        sys.exit(1)
    df = pd.read_csv(p, dtype=str)
    # Strip whitespace from column names
    df.columns = df.columns.str.strip()
    return df


def coerce_numerics(df: pd.DataFrame) -> pd.DataFrame:
    """Convert amount columns to float, dates to datetime."""
    for col in ["debit", "credit", "amount_local", "amount_reporting"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    for col in ["posting_date", "effective_date", "approval_timestamp"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")
    if "line_number" in df.columns:
        df["line_number"] = pd.to_numeric(df["line_number"], errors="coerce")
    return df


# ---------------------------------------------------------------------------
# Benford's Law
# ---------------------------------------------------------------------------


def leading_digits(amounts: pd.Series, position: int = 1) -> list[int]:
    """Extract the first or second significant digit from a series of amounts."""
    digits = []
    for val in amounts:
        if val <= 0:
            continue
        s = f"{val:.2f}".lstrip("0").lstrip(".")
        s = s.replace(".", "")
        if len(s) >= position:
            digits.append(int(s[position - 1]))
    return digits


def benfords_test(
    amounts: pd.Series, position: int = 1
) -> dict:
    """Run Benford's Law chi-squared test on first or second digit."""
    digits = leading_digits(amounts, position)
    if not digits:
        return {"chi_squared": 0, "p_value": 1.0, "n": 0, "pass": True,
                "observed": [], "expected": []}

    n = len(digits)
    expected_dist = BENFORD_FIRST if position == 1 else BENFORD_SECOND
    digit_range = range(1, 10) if position == 1 else range(0, 10)

    counts = Counter(digits)
    observed_freq = [counts.get(d, 0) / n for d in digit_range]
    expected_freq = [expected_dist[d] for d in digit_range]

    # Chi-squared
    observed_counts = [counts.get(d, 0) for d in digit_range]
    expected_counts = [expected_dist[d] * n for d in digit_range]

    chi2, p_value = stats.chisquare(observed_counts, f_exp=expected_counts)

    return {
        "observed": [round(f, 4) for f in observed_freq],
        "expected": [round(f, 4) for f in expected_freq],
        "chi_squared": round(chi2, 2),
        "p_value": round(p_value, 4),
        "n": n,
        "pass": p_value >= 0.05,
    }


# ---------------------------------------------------------------------------
# Duplicate detection
# ---------------------------------------------------------------------------


def detect_duplicates(df: pd.DataFrame, window_days: int = 5) -> list[dict]:
    """Find entries with same amount + same account within a date window."""
    results = []
    amount_col = "debit"  # Check both sides
    df_work = df.copy()
    df_work["amount"] = df_work["debit"].where(df_work["debit"] > 0, df_work["credit"])

    grouped = df_work.groupby(["account_number", "amount"])
    for (account, amount), group in grouped:
        if len(group) < 2 or amount == 0:
            continue
        group = group.sort_values("posting_date")
        dates = group["posting_date"].tolist()
        journal_ids = group["journal_id"].tolist()
        for i in range(len(dates)):
            for j in range(i + 1, len(dates)):
                if pd.isna(dates[i]) or pd.isna(dates[j]):
                    continue
                delta = abs((dates[j] - dates[i]).days)
                if delta <= window_days:
                    results.append({
                        "amount": float(amount),
                        "account_number": str(account),
                        "journal_ids": [str(journal_ids[i]), str(journal_ids[j])],
                        "posting_dates": [
                            dates[i].strftime("%Y-%m-%d"),
                            dates[j].strftime("%Y-%m-%d"),
                        ],
                        "days_apart": delta,
                    })
    return results


# ---------------------------------------------------------------------------
# Threshold proximity
# ---------------------------------------------------------------------------


def detect_threshold_proximity(
    df: pd.DataFrame, authority_df: pd.DataFrame, pct: float = 0.95
) -> list[dict]:
    """Find entries where amounts are within (1-pct)% of the approver's limit."""
    results = []
    if "max_approval_amount" not in authority_df.columns:
        return results

    auth = authority_df.copy()
    auth["max_approval_amount"] = pd.to_numeric(
        auth["max_approval_amount"], errors="coerce"
    )
    limit_map = dict(zip(auth["user_id"], auth["max_approval_amount"]))

    for _, row in df.iterrows():
        approver = row.get("approved_by")
        if pd.isna(approver) or approver not in limit_map:
            continue
        limit = limit_map[approver]
        if pd.isna(limit) or limit <= 0:
            continue
        amount = max(row.get("debit", 0), row.get("credit", 0))
        if amount <= 0:
            continue
        ratio = amount / limit
        if pct <= ratio < 1.0:
            results.append({
                "journal_id": str(row.get("journal_id", "")),
                "line_number": int(row.get("line_number", 0)),
                "amount": float(amount),
                "approver": str(approver),
                "approver_limit": float(limit),
                "proximity_pct": round(ratio, 4),
            })
    return results


# ---------------------------------------------------------------------------
# Period-end concentration
# ---------------------------------------------------------------------------


def period_end_concentration(
    df: pd.DataFrame, period_end: datetime, days: int = 3, threshold: float = 0.25
) -> dict:
    """Compute what fraction of entries fall in the last N calendar days of the period."""
    total = len(df)
    if total == 0:
        return {
            "total_entries": 0, "last_3_days_entries": 0,
            "last_3_days_pct": 0.0, "threshold": threshold, "flag": False,
        }

    cutoff = period_end - timedelta(days=days)
    late = df[df["posting_date"] >= cutoff]
    pct = len(late) / total

    return {
        "total_entries": total,
        "last_3_days_entries": len(late),
        "last_3_days_pct": round(pct, 4),
        "threshold": threshold,
        "flag": pct > threshold,
    }


# ---------------------------------------------------------------------------
# Outlier detection
# ---------------------------------------------------------------------------


def detect_outliers(df: pd.DataFrame, z_threshold: float = 3.0) -> list[dict]:
    """Detect entries with amounts > z_threshold standard deviations from account mean."""
    results = []
    df_work = df.copy()
    df_work["amount"] = df_work["debit"].where(df_work["debit"] > 0, df_work["credit"])

    for account, group in df_work.groupby("account_number"):
        amounts = group["amount"]
        if len(amounts) < 5:
            continue
        mean = amounts.mean()
        std = amounts.std()
        if std == 0:
            continue
        for idx, row in group.iterrows():
            z = abs((row["amount"] - mean) / std)
            if z > z_threshold:
                results.append({
                    "journal_id": str(row.get("journal_id", "")),
                    "line_number": int(row.get("line_number", 0)),
                    "account_number": str(account),
                    "amount": float(row["amount"]),
                    "account_mean": round(float(mean), 2),
                    "account_std": round(float(std), 2),
                    "z_score": round(float(z), 2),
                })
    return results


# ---------------------------------------------------------------------------
# Build context for the agent
# ---------------------------------------------------------------------------


def compute_all_statistics(
    df: pd.DataFrame, authority_df: pd.DataFrame,
    period_end: datetime,
) -> dict:
    """Run all pre-computation and return a statistics dict."""
    amounts = df["debit"].where(df["debit"] > 0, df["credit"])
    amounts = amounts[amounts > 0]

    return {
        "benfords_first_digit": benfords_test(amounts, position=1),
        "benfords_second_digit": benfords_test(amounts, position=2),
        "duplicates": detect_duplicates(df),
        "threshold_proximity": detect_threshold_proximity(df, authority_df),
        "period_end_concentration": period_end_concentration(df, period_end),
        "outliers": detect_outliers(df),
    }


def truncate_csv_for_context(df: pd.DataFrame, max_rows: int = 2000) -> str:
    """Convert DataFrame to CSV string, truncating if necessary."""
    if len(df) <= max_rows:
        return df.to_csv(index=False)
    # Take first and last chunks so agent sees period-end entries
    head = df.head(max_rows // 2)
    tail = df.tail(max_rows // 2)
    truncated = pd.concat([head, tail])
    csv_str = truncated.to_csv(index=False)
    omitted = len(df) - max_rows
    csv_str += f"\n[... {omitted} rows omitted for context limits ...]\n"
    return csv_str


def build_user_message(
    entries_df: pd.DataFrame,
    coa_df: pd.DataFrame,
    authority_df: pd.DataFrame,
    stats: dict,
    params: dict,
) -> str:
    """Construct the user message containing all data and parameters."""
    sections = []

    sections.append("## Review Parameters\n")
    sections.append(json.dumps(params, indent=2, default=str))

    sections.append("\n\n## Pre-Computed Statistics\n")
    sections.append(json.dumps(stats, indent=2, default=str))

    sections.append("\n\n## Journal Entry Data\n")
    sections.append(truncate_csv_for_context(entries_df))

    sections.append("\n\n## Chart of Accounts\n")
    sections.append(coa_df.to_csv(index=False))

    sections.append("\n\n## Approval Authority Matrix\n")
    sections.append(authority_df.to_csv(index=False))

    sections.append("\n\nPerform the full SOX journal entry review per the system prompt. "
                    "Return findings as JSON only.")

    return "\n".join(sections)


# ---------------------------------------------------------------------------
# Agent invocation
# ---------------------------------------------------------------------------


def load_system_prompt() -> str:
    """Read the system prompt from the markdown file."""
    if not PROMPT_FILE.exists():
        print(f"ERROR: System prompt not found: {PROMPT_FILE}", file=sys.stderr)
        sys.exit(1)
    return PROMPT_FILE.read_text(encoding="utf-8")


def run_review(
    system_prompt: str, user_message: str, model: str
) -> dict:
    """Send the review request to Claude and parse the JSON response."""
    client = anthropic.Anthropic()

    print(f"Sending review to {model}...")
    print(f"  System prompt: {len(system_prompt):,} chars")
    print(f"  User message:  {len(user_message):,} chars")

    response = client.messages.create(
        model=model,
        max_tokens=16384,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
    )

    raw = response.content[0].text

    # Parse JSON — strip any accidental markdown fences
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
    if text.endswith("```"):
        text = text.rsplit("\n", 1)[0]
    text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        print(f"WARNING: Could not parse agent response as JSON: {e}", file=sys.stderr)
        print("Raw response saved to sox_review_raw_response.txt", file=sys.stderr)
        Path("sox_review_raw_response.txt").write_text(raw, encoding="utf-8")
        return {"raw_response": raw, "parse_error": str(e)}


# ---------------------------------------------------------------------------
# Markdown report generation
# ---------------------------------------------------------------------------


def format_report(result: dict, output_path: Path) -> str:
    """Convert the JSON findings into a human-readable Markdown report."""
    lines = []
    lines.append("# SOX Journal Entry Review Report\n")

    meta = result.get("review_metadata", {})
    if meta:
        lines.append("## Review Metadata\n")
        lines.append(f"| Field | Value |")
        lines.append(f"|---|---|")
        for k, v in meta.items():
            lines.append(f"| {k} | {v} |")
        lines.append("")

    summary = result.get("summary", {})
    if summary:
        lines.append("## Summary\n")
        lines.append(f"**Total findings:** {summary.get('total_findings', 'N/A')}\n")
        by_sev = summary.get("by_severity", {})
        if by_sev:
            lines.append("| Severity | Count |")
            lines.append("|---|---|")
            for sev in ["critical", "high", "medium", "low"]:
                lines.append(f"| {sev.capitalize()} | {by_sev.get(sev, 0)} |")
            lines.append("")
        by_cat = summary.get("by_category", {})
        if by_cat:
            lines.append("| Category | Count |")
            lines.append("|---|---|")
            for cat, count in by_cat.items():
                lines.append(f"| {cat} | {count} |")
            lines.append("")

    # Control attestation
    ctrl = result.get("control_attestation", {})
    if ctrl:
        lines.append("## Control Attestation\n")
        lines.append(f"- All entries approved: **{ctrl.get('all_entries_approved', 'N/A')}**")
        lines.append(f"- Unapproved entries: **{ctrl.get('unapproved_entry_count', 0)}**")
        lines.append(f"- Segregation violations: **{ctrl.get('segregation_violations', 0)}**")
        lines.append(f"- Authority exceedances: **{ctrl.get('authority_exceedances', 0)}**")
        assessment = ctrl.get("overall_control_assessment", "")
        if assessment:
            lines.append(f"\n> {assessment}\n")

    # Transformation integrity
    xform = result.get("transformation_integrity", {})
    if xform:
        lines.append("## Transformation Integrity\n")
        lines.append(f"- All entries balanced: **{xform.get('all_entries_balanced', 'N/A')}**")
        lines.append(f"- Trial balance balanced: **{xform.get('trial_balance_balanced', 'N/A')}**")
        lines.append(f"- Unmapped accounts: **{xform.get('unmapped_accounts', 0)}**")
        assessment = xform.get("overall_integrity_assessment", "")
        if assessment:
            lines.append(f"\n> {assessment}\n")

    # Statistics
    stat = result.get("statistics", {})
    if stat:
        lines.append("## Statistical Tests\n")
        for test_name, test_data in stat.items():
            if isinstance(test_data, dict):
                lines.append(f"### {test_name}\n")
                interp = test_data.get("interpretation", "")
                if interp:
                    lines.append(f"> {interp}\n")
                lines.append(f"- Chi-squared: {test_data.get('chi_squared', 'N/A')}")
                lines.append(f"- p-value: {test_data.get('p_value', 'N/A')}")
                passed = test_data.get("pass", test_data.get("flag"))
                lines.append(f"- Pass: {passed}")
                lines.append("")

    # Compound risk entries
    compound = result.get("compound_risk_entries", [])
    if compound:
        lines.append("## Elevated / Compound Risk Entries\n")
        lines.append("| Priority | Journal ID | Label | Findings | Amount |")
        lines.append("|---|---|---|---|---|")
        for entry in compound:
            lines.append(
                f"| {entry.get('recommended_priority', '')} "
                f"| {entry.get('journal_id', '')} "
                f"| {entry.get('compound_label', '')} "
                f"| {', '.join(entry.get('finding_ids', []))} "
                f"| {entry.get('total_amount', '')} |"
            )
        lines.append("")

    # Individual findings
    findings = result.get("findings", [])
    if findings:
        lines.append("## Detailed Findings\n")
        for f in findings:
            sev = f.get("severity", "")
            sev_marker = {"Critical": "!!!", "High": "!!"}.get(sev, "!")
            lines.append(f"### [{sev_marker}] {f.get('finding_id', '')} — {f.get('check_name', '')}\n")
            lines.append(f"- **Severity:** {sev}")
            lines.append(f"- **Category:** {f.get('category', '')}")
            lines.append(f"- **Journal ID:** {f.get('journal_id', '')}")
            lines.append(f"- **Regulatory basis:** {f.get('regulatory_basis', '')}")

            evidence = f.get("evidence", {})
            if evidence:
                lines.append(f"- **Evidence:**")
                for ek, ev in evidence.items():
                    lines.append(f"  - {ek}: `{ev}`")

            co = f.get("co_occurring_flags", [])
            if co:
                lines.append(f"- **Co-occurring flags:** {', '.join(co)}")

            action = f.get("recommended_action", "")
            if action:
                lines.append(f"- **Recommended action:** {action}")
            lines.append("")

    # Footer
    lines.append("---\n")
    lines.append("*This report was generated by the SOX Journal Entry Review Agent. "
                 "Findings are flags for investigation, not conclusions of fraud. "
                 "Refer to PCAOB AS 2401, AS 2201, and COSO 2013 for authoritative guidance.*\n")

    report = "\n".join(lines)
    output_path.write_text(report, encoding="utf-8")
    return report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="SOX Journal Entry Review Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--entries", required=True, help="Path to journal entries CSV")
    parser.add_argument("--coa", required=True, help="Path to chart of accounts CSV")
    parser.add_argument("--authority", required=True, help="Path to approval authority matrix CSV")
    parser.add_argument("--period-start", required=True, help="Period start date (YYYY-MM-DD)")
    parser.add_argument("--period-end", required=True, help="Period end date (YYYY-MM-DD)")
    parser.add_argument("--close-date", required=True, help="Books close date (YYYY-MM-DD)")
    parser.add_argument("--materiality", type=float, default=25000.0,
                        help="Materiality threshold in reporting currency (default: 25000)")
    parser.add_argument("--business-hours-start", default="08:00",
                        help="Start of business hours (default: 08:00)")
    parser.add_argument("--business-hours-end", default="18:00",
                        help="End of business hours (default: 18:00)")
    parser.add_argument("--holidays", default="",
                        help="Comma-separated holiday dates (YYYY-MM-DD)")
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help=f"Claude model to use (default: {DEFAULT_MODEL})")
    parser.add_argument("--output-dir", default=".", help="Output directory for reports")
    parser.add_argument("--max-rows", type=int, default=2000,
                        help="Max journal entry rows per agent call (default: 2000)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Compute statistics and build prompt, but don't call the agent")
    return parser.parse_args()


def main():
    args = parse_args()

    # Load data
    print("Loading data...")
    entries_df = load_csv(args.entries, "Journal entries")
    coa_df = load_csv(args.coa, "Chart of accounts")
    authority_df = load_csv(args.authority, "Approval authority")

    entries_df = coerce_numerics(entries_df)

    period_end = datetime.strptime(args.period_end, "%Y-%m-%d")

    # Pre-compute statistics
    print("Computing statistics...")
    pre_stats = compute_all_statistics(entries_df, authority_df, period_end)

    print(f"  Benford 1st digit: chi2={pre_stats['benfords_first_digit']['chi_squared']}, "
          f"p={pre_stats['benfords_first_digit']['p_value']}, "
          f"pass={pre_stats['benfords_first_digit']['pass']}")
    print(f"  Benford 2nd digit: chi2={pre_stats['benfords_second_digit']['chi_squared']}, "
          f"p={pre_stats['benfords_second_digit']['p_value']}, "
          f"pass={pre_stats['benfords_second_digit']['pass']}")
    print(f"  Duplicates found: {len(pre_stats['duplicates'])}")
    print(f"  Threshold proximity: {len(pre_stats['threshold_proximity'])}")
    print(f"  Period-end concentration: {pre_stats['period_end_concentration']['last_3_days_pct']:.1%}")
    print(f"  Outliers: {len(pre_stats['outliers'])}")

    # Build review parameters
    review_params = {
        "period_start": args.period_start,
        "period_end": args.period_end,
        "close_date": args.close_date,
        "materiality_threshold": args.materiality,
        "business_hours_start": args.business_hours_start,
        "business_hours_end": args.business_hours_end,
        "holidays": [h.strip() for h in args.holidays.split(",") if h.strip()],
    }

    # Build messages
    system_prompt = load_system_prompt()
    user_message = build_user_message(
        entries_df, coa_df, authority_df, pre_stats, review_params
    )

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.dry_run:
        print("\n--- DRY RUN ---")
        print(f"System prompt length: {len(system_prompt):,} chars")
        print(f"User message length:  {len(user_message):,} chars")
        dry_path = output_dir / "sox_review_dry_run.json"
        dry_path.write_text(json.dumps({
            "review_params": review_params,
            "pre_computed_statistics": pre_stats,
            "system_prompt_length": len(system_prompt),
            "user_message_length": len(user_message),
        }, indent=2, default=str), encoding="utf-8")
        print(f"Dry-run output saved to: {dry_path}")
        return

    # Run the agent
    result = run_review(system_prompt, user_message, args.model)

    # Save JSON output
    json_path = output_dir / "sox_review_findings.json"
    json_path.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(f"\nJSON findings saved to: {json_path}")

    # Generate Markdown report
    if "raw_response" not in result:
        md_path = output_dir / "sox_review_report.md"
        format_report(result, md_path)
        print(f"Markdown report saved to: {md_path}")
    else:
        print("WARNING: Could not generate Markdown report due to JSON parse failure.",
              file=sys.stderr)

    # Print summary
    summary = result.get("summary", {})
    if summary:
        print("\n=== REVIEW SUMMARY ===")
        print(f"Total findings: {summary.get('total_findings', 'N/A')}")
        by_sev = summary.get("by_severity", {})
        for sev in ["critical", "high", "medium", "low"]:
            print(f"  {sev.capitalize():>8}: {by_sev.get(sev, 0)}")

    ctrl = result.get("control_attestation", {})
    if ctrl:
        print(f"\nControl issues:")
        print(f"  Unapproved entries:     {ctrl.get('unapproved_entry_count', 0)}")
        print(f"  Segregation violations: {ctrl.get('segregation_violations', 0)}")
        print(f"  Authority exceedances:  {ctrl.get('authority_exceedances', 0)}")


if __name__ == "__main__":
    main()
