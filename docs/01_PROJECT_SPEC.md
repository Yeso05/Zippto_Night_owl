# 01 — Project Specification & Evaluation Strategy

## 1. Business Problem
**Zippto**, a 10-minute quick-commerce grocery app operating in **4 Indian cities** (Bengaluru, Mumbai, Gurugram, Hyderabad), launched **Night Owl** (00:00–04:00 IST delivery) 8 weeks ago on **28 September 2026** (Week 9 of a 16-week dataset starting 3 August 2026).

At launch, Zippto randomized its 42,000 customers into two groups:
- **`free_delivery`** (21,098 users): ₹0 delivery fee on night orders (waiving the ₹25 night fee).
- **`control`** (20,902 users): Paid the standard ₹25 night delivery fee.

**The Executive Conflict:**
- **CFO's Thesis:** Late-night operations burn cash due to higher night rider payouts (₹58 vs. ₹34–₹42), ₹2,300/store/night fixed dark-store overhead, smaller baskets, higher refunds, and waived delivery fees.
- **Growth's Thesis:** Night delivery + free delivery builds a sticky customer habit (85.7% repeat rate and +14.85% order lift).

**Your Objective:** Settle the debate decisively with cleaned data, SQL rigor, statistical testing, interactive scenario modeling, and a grounded Gen AI copilot.

---

## 2. Mandatory Deliverables & Submission Rules
1. **Public GitHub Repository** (MUST be created after the problem brief unlocks):
   - Reproducible modular SQL pipeline (`sql/01`–`04`) + Python build/test pipeline.
   - Automated `pytest` data quality and business-question verification suite.
   - Clean, atomic commit history (avoid a single monolithic commit).
2. **Live Public Dashboard URL** (Streamlit Community Cloud recommended — zero login walls):
   - Fast cold start (`< 5 seconds` via pre-built DuckDB or cached parquet views).
   - 4 focused decision tabs + interactive CFO What-If Simulator + crash-proof Gen AI Analyst.
3. **Public Executive Report Document** (`report/Zippto_Night_Owl_Executive_Report.pdf` in repo and/or public Google Drive/Doc link):
   - Tight **3-page Pyramid-Principle Executive Memo**.
   - Must contain the **12-question answer table with exact SQL queries**.

---

## 3. Surviving the 10,000+ Submission Funnel
Reviewers screen submissions in two passes:
- **Pass 1 (Automated / 30-Second Screen):** Checks public accessibility in Incognito mode, verifies Q1–Q12 accuracy against ground truth (especially Q1, Q6, Q7, Q10, Q11, Q12), and checks SQL reproducibility.
- **Pass 2 (Hiring Manager Deep Dive — Top 1%):**
  1. Did the analyst catch the **Week 9–16 experiment decay** (`+36.6%` in Week 9 -> `-0.03%` in Week 16), proving free delivery created a novelty spike rather than a permanent habit?
  2. Did the analyst test the **Daytime Halo** (Pre vs. Post daytime orders) and total customer variable CM (`-₹7.47/user`, p = 0.020)?
  3. Did the analyst prove that **every night order is variable-margin positive (`+₹61.99` on Control)** and that the true cash leak is **fixed dark-store under-utilization in Gurugram & Hyderabad (83.8% of total loss)** + **unnecessary subsidies**?
  4. Did the analyst diagnose **night refund root cause** (2.72% vs 1.81% despite better 80.3% on-time delivery, identical for on-time and late orders -> warehouse picking/quality defect, not rider delay)?
  5. Does the **Gen AI** component genuinely work without hallucinating or crashing when no API key is provided?
