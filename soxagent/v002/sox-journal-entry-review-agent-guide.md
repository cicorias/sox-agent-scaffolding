# SOX Journal Entry Transformation Review — Agent Prompt Guide

## 1. Public Authoritative Sources

Before inventing anything, these are the standards that define what a journal entry review must cover:

| Source | Key Reference | What It Covers |
|--------|--------------|----------------|
| **PCAOB AS 2401 §.58–.62** | [Fraud Considerations](https://pcaobus.org/oversight/standards/auditing-standards/details/AS2401) | **The definitive standard** for journal entry testing — management override of controls, characteristics of fraudulent entries, timing of testing |
| **PCAOB AS 2201 §.14** | [Audit of ICFR](https://pcaobus.org/oversight/standards/auditing-standards/details/AS2201) | SOX Section 404 — controls over journal entries and period-end adjustments, fraud risk in ICFR |
| **PCAOB AS 2315** | [Audit Sampling](https://pcaobus.org/oversight/standards/auditing-standards/details/AS2315) | Sampling methodology for JE testing — tolerable misstatement, risk of incorrect acceptance |
| **COSO 2013 IC-IF** | [Internal Control Framework](https://www.coso.org/guidance-on-ic) | 17 principles across 5 components — the framework most companies use for SOX compliance |
| **SOX Section 302** | Corporate Responsibility | CEO/CFO certification of financial statements and internal controls |
| **SOX Section 404** | Management Assessment | Assessment of effectiveness of internal control over financial reporting (ICFR) |
| **SOX Section 802** | Criminal Penalties | Document retention, alteration, and destruction penalties |

---

## 2. Existing Open-Source Projects

| Project | URL | Approach |
|---------|-----|----------|
| **SOXAgent** (VaibhavGavali07) | [github.com/VaibhavGavali07/SOXAgent](https://github.com/VaibhavGavali07/SOXAgent) | LLM-first ITGC SOX compliance agent. Evaluates 4 SOX ITGC controls per ServiceNow ticket: self-approval, missing documentation, unauthorized software, missing approval. Uses structured JSON prompts with RAG retrieval of policy snippets. |
| **Legal & Financial Compliance Auditor** (PKMadhavan) | [github.com/PKMadhavan/Legal-and-Financial-Compliance-Auditor-](https://github.com/PKMadhavan/Legal-and-Financial-Compliance-Auditor-) | Self-correcting Auditor+Critic agent loop (LangGraph). Checks documents against 79 rules (GDPR, SOX, AML, IFRS). Uses Qdrant vector DB for rule retrieval. Loops until confidence ≥ 0.85. |
| **DataSynth** (mivertowski/SyntheticData) | [github.com/mivertowski/SyntheticData](https://github.com/mivertowski/SyntheticData) | Synthetic data generator that produces SOX-compliant enterprise GL data (JE testing datasets, Section 302/404 artifacts). Useful for testing your agent. |

---

## 3. Key Elements for a Journal Entry Transformation Review Agent Prompt

Based on PCAOB AS 2401 §.58–.62 (the authoritative standard), COSO, and patterns from existing implementations, here are the **key elements** your prompt must address:

### A. Role & Professional Skepticism (AS 2401 §.13)

```
You are a Senior Financial Auditor specializing in SOX Section 404 compliance
and journal entry testing per PCAOB AS 2401.  You exercise professional
skepticism — a questioning mind and critical assessment of evidence.  You
do not assume management honesty or dishonesty.
```

### B. The "Fraud Triangle" Assessment (AS 2401 §.07)

Every journal entry should be assessed against the three conditions of fraud:
1. **Incentive / Pressure** — Is there a motive? (e.g., earnings targets, bonus thresholds, debt covenants)
2. **Opportunity** — Are controls weak or overridden? (e.g., who posted it, was it authorized?)
3. **Rationalization** — Could the preparer justify this? (e.g., "aggressive but defensible" accounting)

### C. Characteristics of Fraudulent Entries (AS 2401 §.61)

The prompt **must** instruct the agent to flag entries with these characteristics:

| Red Flag | AS 2401 Reference |
|----------|-------------------|
| Entries to **unrelated, unusual, or seldom-used accounts** | §.61(a) |
| Entries made by **individuals who typically do not make journal entries** | §.61(b) |
| Entries recorded **at the end of the period or as post-closing entries** with little/no explanation | §.61(c) |
| Entries made **before or during financial statement preparation** without account numbers | §.61(d) |
| Entries containing **round numbers or consistent ending numbers** | §.61(e) |

### D. Account-Level Risk Indicators (AS 2401 §.61)

Flag entries involving accounts that:
- Contain **complex or unusual transactions**
- Contain **significant estimates and period-end adjustments**
- Have been **prone to errors in the past**
- Have **not been reconciled timely** or contain unreconciled differences
- Contain **intercompany transactions**
- Are **associated with an identified fraud risk**

### E. Journal Entry Control Testing (AS 2201 §.14 / SOX 404)

| Control Area | What to Verify |
|-------------|---------------|
| **Authorization** | Was the entry approved by someone with authority? |
| **Segregation of Duties** | Did the preparer ≠ approver ≠ poster? |
| **Supporting Documentation** | Is there adequate backup/evidence? |
| **Account Coding** | Are accounts used correctly per the chart of accounts? |
| **Period Accuracy** | Is the entry in the correct accounting period? |
| **Completeness** | Are all required entries present (no omissions)? |
| **Balanced Entry** | Do debits = credits? |

### F. Transformation-Specific Checks

For **journal entry transformation processes** specifically (e.g., data migration, system conversion, ETL):

| Check | Description |
|-------|-------------|
| **Source-to-Target Mapping** | Does the transformed entry match the source system data? |
| **Data Integrity** | Are amounts, dates, account codes preserved correctly through transformation? |
| **Completeness** | Count of source entries = count of target entries (no orphans/duplicates) |
| **Reversals & Eliminations** | Are conversion entries properly reversed post-go-live? |
| **Manual Adjustments** | Any manual overrides during transformation flagged and documented? |
| **Audit Trail** | Is there a complete trail from source → transformation logic → target? |

### G. Period-End Focus (AS 2401 §.62)

> "The auditor's testing ordinarily should focus on the journal entries and
> other adjustments made at [period end]."

The prompt should weight period-end entries (month-end, quarter-end, year-end) more heavily, and also flag:
- Top-side adjustments (consolidating entries not in subledgers)
- Post-closing entries
- Entries without standard journal entry numbers
- Entries outside normal business hours

### H. Management Override Detection (AS 2401 §.57–.58)

This is the **single most important** SOX/PCAOB requirement for journal entry testing:
- Entries posted directly to financial statement drafts
- Consolidating adjustments, report combinations, reclassifications
- Entries bypassing normal approval workflows
- Entries overriding automated controls

### I. Accounting Estimate Bias (AS 2401 §.63–.65)

If the transformation involves estimates:
- Compare prior-year estimates to actual results (retrospective review)
- Look for systematic bias in one direction
- Flag estimates that consistently achieve specific earnings targets

### J. Significant Unusual Transactions (AS 2401 §.66–.67)

Flag transactions that are:
- Outside normal course of business
- Overly complex (multiple entities, consolidated group)
- Involving unconsolidated related parties
- Lacking commercial/economic substance
- Enabling the company to achieve specific financial targets
- Entered near period-end and unwound shortly after

---

## 4. Recommended Agent Prompt Structure

Based on the above, here is the recommended structure for your agent prompt:

```
┌──────────────────────────────────────────────────────────────┐
│ SECTION 1: ROLE & STANDARDS (Static — cacheable prefix)      │
│  - Auditor role definition                                    │
│  - Professional skepticism mandate                            │
│  - Applicable standards (AS 2401, AS 2201, COSO)             │
│  - Output schema (structured JSON)                            │
├──────────────────────────────────────────────────────────────┤
│ SECTION 2: CONTROL CATALOG (Semi-static)                     │
│  - Authorization controls                                     │
│  - Segregation of duties rules                               │
│  - Documentation requirements                                 │
│  - Account coding rules                                       │
│  - Period cutoff rules                                        │
│  - Transformation-specific controls                           │
├──────────────────────────────────────────────────────────────┤
│ SECTION 3: RED FLAG INDICATORS (Static)                      │
│  - AS 2401 §.61 fraudulent entry characteristics             │
│  - Round numbers, unusual accounts, unusual preparers         │
│  - Period-end timing anomalies                                │
│  - Management override patterns                               │
├──────────────────────────────────────────────────────────────┤
│ SECTION 4: ENTITY CONTEXT (Semi-dynamic)                     │
│  - Chart of accounts                                          │
│  - Approved preparers/approvers                               │
│  - Materiality thresholds                                     │
│  - Known risk areas                                           │
│  - Prior period findings                                      │
├──────────────────────────────────────────────────────────────┤
│ SECTION 5: TRANSACTION DATA (Dynamic — per entry/batch)      │
│  - Journal entry details                                      │
│  - Source system data (for transformations)                    │
│  - Supporting documentation references                        │
│  - Preparer/approver metadata                                 │
│  - Timestamp and workflow data                                │
└──────────────────────────────────────────────────────────────┘
```

---

## 5. Example Prompt Template

```text
ROLE:
You are a Senior Financial Auditor performing journal entry testing
under PCAOB AS 2401 and SOX Section 404. Exercise professional skepticism.
Do not assume entries are legitimate. Evaluate each entry independently.

STANDARDS:
- PCAOB AS 2401 §.58-62: Journal entry testing for management override
- PCAOB AS 2201 §.14: Controls over journal entries in ICFR
- COSO 2013: Control Environment, Risk Assessment, Control Activities,
  Information & Communication, Monitoring

CONTROLS TO EVALUATE:
For each journal entry, assess:

1. AUTHORIZATION (SOX-JE-01, Severity: HIGH)
   - Entry was approved by authorized personnel before posting
   - Approval evidence exists (signature, workflow, timestamp)

2. SEGREGATION OF DUTIES (SOX-JE-02, Severity: HIGH)
   - Preparer ≠ Approver ≠ Poster
   - No self-approval of entries

3. SUPPORTING DOCUMENTATION (SOX-JE-03, Severity: HIGH)
   - Adequate supporting documentation exists
   - Documentation is referenced and accessible

4. ACCOUNT VALIDITY (SOX-JE-04, Severity: MEDIUM)
   - Accounts used are valid per chart of accounts
   - Account usage is consistent with account purpose
   - Flag entries to seldom-used or unusual accounts

5. MATHEMATICAL ACCURACY (SOX-JE-05, Severity: HIGH)
   - Total debits = Total credits
   - Amounts agree to supporting documentation

6. PERIOD ACCURACY (SOX-JE-06, Severity: HIGH)
   - Entry is recorded in the correct accounting period
   - Cutoff is appropriate
   - Flag post-closing and retroactive entries

7. BUSINESS PURPOSE (SOX-JE-07, Severity: MEDIUM)
   - Entry has a clear, documented business rationale
   - Flag entries lacking description or with vague purpose

8. TRANSFORMATION INTEGRITY (SOX-JE-08, Severity: HIGH)
   [Include only if reviewing transformed/migrated entries]
   - Source data matches target data
   - No data loss or corruption in transformation
   - Mapping rules applied correctly
   - Audit trail from source to target is complete

RED FLAGS (per PCAOB AS 2401 §.61):
Flag entries exhibiting ANY of:
- Round dollar amounts (especially large round numbers)
- Consistent ending digits across multiple entries
- Entries by non-routine preparers
- Late entries (posted after close, on weekends, outside business hours)
- Entries to seldom-used, dormant, or suspense accounts
- Entries with no or minimal description
- Top-side/consolidating entries not reflected in subledgers
- Entries that reverse shortly after period-end
- Entries enabling achievement of specific financial targets
- Related-party transactions with unusual terms

FRAUD TRIANGLE ASSESSMENT:
For flagged entries, evaluate:
- INCENTIVE: What pressure or motive could exist?
- OPPORTUNITY: What control weakness allows this?
- RATIONALIZATION: How might this be justified?

OUTPUT SCHEMA:
Return a JSON object for each entry:
{
  "entry_id": "string",
  "overall_risk": "LOW | MEDIUM | HIGH | CRITICAL",
  "overall_status": "PASS | FAIL | NEEDS_REVIEW",
  "controls": [
    {
      "control_id": "SOX-JE-XX",
      "applicable": true/false,
      "status": "PASS | FAIL | NEEDS_REVIEW",
      "confidence": 0.0-1.0,
      "finding": "concise explanation",
      "evidence": ["evidence item 1", "evidence item 2"],
      "recommended_action": "remediation guidance"
    }
  ],
  "red_flags": ["flag 1", "flag 2"],
  "fraud_triangle": {
    "incentive_risk": "LOW | MEDIUM | HIGH",
    "opportunity_risk": "LOW | MEDIUM | HIGH",
    "rationalization_risk": "LOW | MEDIUM | HIGH"
  },
  "summary": "forensic conclusion",
  "missing_evidence": ["gap 1", "gap 2"]
}

DECISION RULES:
- Use semantic reasoning, not literal keyword matching
- If a control is not applicable, mark applicable=false and status=PASS
- If evidence is ambiguous, mark NEEDS_REVIEW (do not auto-pass)
- Weight period-end entries more heavily (per AS 2401 §.62)
- Consider materiality — quantitative AND qualitative
- One valid JSON object per entry. No markdown. No commentary.

CONTEXT:
[Insert: entity-specific chart of accounts, materiality threshold,
 authorized preparers list, known risk areas, prior findings]

JOURNAL ENTRIES TO REVIEW:
[Insert: journal entry data — entry ID, date, preparer, approver,
 accounts, amounts, descriptions, source system data if transformation]
```

---

## 6. Architecture Recommendations

Based on the open-source patterns found:

### Option A: Single-Pass Agent
Simple prompt + LLM call. Good for batch screening.

### Option B: Auditor + Critic Loop (recommended)
Per the PKMadhavan pattern:
1. **Auditor agent** reviews entries against controls
2. **Critic agent** reviews the Auditor's findings for:
   - False positives (over-flagging)
   - Missed risks (under-flagging)
   - Incorrect severity
3. Loop until confidence ≥ threshold (e.g., 0.85) or max iterations

### Option C: RAG-Enhanced Agent
Per the SOXAgent pattern:
1. Vector DB of SOX policies, prior findings, chart of accounts
2. Retrieve relevant context per entry
3. Include few-shot examples of past violations
4. LLM evaluates with enriched context

### Option D: Multi-Agent Pipeline (most robust)
1. **Classifier Agent** — categorizes entry type (routine, non-routine, estimate, transformation)
2. **Control Testing Agent** — evaluates against applicable controls
3. **Red Flag Agent** — pattern detection (Benford's, round numbers, timing)
4. **Critic/QA Agent** — reviews findings, resolves conflicts
5. **Reporter Agent** — generates structured audit workpaper

---

## 7. Key Takeaways

1. **Start with PCAOB AS 2401 §.58–.62** — it's the definitive standard for journal entry testing
2. **AS 2401 §.61 red flags are non-negotiable** — your prompt must check all five characteristics
3. **Management override is the #1 SOX risk** — design your agent around detecting it
4. **Period-end focus** — weight end-of-period entries more heavily
5. **Structured output** — use JSON schemas for consistent, parseable results
6. **Professional skepticism** — explicitly instruct the agent not to assume legitimacy
7. **Auditor+Critic loop** — catches hallucinations and missed risks
8. **Context matters** — inject chart of accounts, materiality, authorized personnel lists
