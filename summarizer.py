import sys
import os
from datetime import date
from pathlib import Path
from dotenv import load_dotenv
from mistralai import Mistral

load_dotenv()

# ─────────────────────────────────────────
#  CONFIG
# ─────────────────────────────────────────
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")
MISTRAL_MODEL   = os.getenv("MISTRAL_MODEL", "mistral-small-latest")

JOBS_FILE       = f"jobs_{date.today()}.txt"
SUMMARIES_FILE  = f"summaries_{date.today()}.txt"
SEPARATOR       = "=" * 80

SYSTEM_PROMPT = """You are a professional job listing summarizer.

Given raw job listing data, produce a clean and consistent English summary using EXACTLY this format — no deviations, no extra text:

**Job Title:** [job title]
**Company:** [company name only, no industry tags]
**Salary:** [concise salary info, e.g. "¥269,000–¥294,000/month" or "Not specified"]
**Location:** [city/region only, keep it short, e.g. "Tokyo" or "Tokyo + Nationwide"]
**About:** [1–2 sentences describing what the company does and what makes this role interesting]

Rules:
- Always use the exact field names and bold markdown above
- If a field is missing or unclear, write "Not specified"
- Keep About to maximum 2 sentences — be concise and factual
- Do not add any intro, outro, or extra commentary
- Salary should use ¥ symbol and /month or /year as appropriate"""


# ─────────────────────────────────────────
#  PARSER — reads the jobs txt file
# ─────────────────────────────────────────
def parse_jobs_file(filepath: str) -> list[dict]:
    """Parse the raw jobs txt file into a list of field dicts."""
    text = Path(filepath).read_text(encoding="utf-8")
    blocks = text.split(SEPARATOR)
    jobs = []

    for block in blocks:
        block = block.strip()
        if not block or block.startswith("Job Scrape"):
            continue

        job = {}
        lines = block.splitlines()
        desc_en_lines = []
        in_desc_en = False

        for line in lines:
            if line.startswith("DESCRIPTION [EN]:"):
                in_desc_en = True
                continue
            if in_desc_en:
                desc_en_lines.append(line)
                continue

            for field in ["SOURCE", "URL", "TITLE [EN]", "COMPANY [EN]",
                          "LOCATION [EN]", "SALARY [EN]", "DEADLINE [EN]"]:
                prefix = f"{field}:"
                if line.startswith(prefix):
                    job[field] = line[len(prefix):].strip()

        job["DESCRIPTION [EN]"] = " ".join(desc_en_lines).strip()[:1500]

        if job.get("TITLE [EN]") or job.get("COMPANY [EN]"):
            jobs.append(job)

    return jobs


# ─────────────────────────────────────────
#  SUMMARISER
# ─────────────────────────────────────────
def build_user_message(job: dict) -> str:
    return (
        f"Job Title: {job.get('TITLE [EN]', 'N/A')}\n"
        f"Company: {job.get('COMPANY [EN]', 'N/A')}\n"
        f"Salary: {job.get('SALARY [EN]', 'N/A')}\n"
        f"Location: {job.get('LOCATION [EN]', 'N/A')}\n"
        f"Description: {job.get('DESCRIPTION [EN]', 'N/A')}"
    )


def summarise_jobs(jobs: list[dict]) -> list[dict]:
    client    = Mistral(api_key=MISTRAL_API_KEY)
    summaries = []

    for i, job in enumerate(jobs, 1):
        print(f"[summariser] {i}/{len(jobs)}: {job.get('TITLE [EN]', '?')[:60]}")
        try:
            response = client.chat.complete(
                model=MISTRAL_MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user",   "content": build_user_message(job)},
                ],
            )
            summary_text = response.choices[0].message.content.strip()
        except Exception as e:
            print(f"[summariser] Error: {e}")
            summary_text = f"**Job Title:** {job.get('TITLE [EN]', 'N/A')}\n(Summary unavailable)"

        summaries.append({
            "url":     job.get("URL", ""),
            "source":  job.get("SOURCE", ""),
            "summary": summary_text,
        })

    return summaries


# ─────────────────────────────────────────
#  OUTPUT
# ─────────────────────────────────────────
def save_summaries(summaries: list[dict]):
    with open(SUMMARIES_FILE, "w", encoding="utf-8") as f:
        f.write(f"Job Summaries — {date.today()}\n")
        f.write(f"Total: {len(summaries)}\n\n")
        for s in summaries:
            f.write(SEPARATOR + "\n")
            f.write(f"SOURCE: {s['source']}\n")
            f.write(f"URL:    {s['url']}\n\n")
            f.write(s["summary"])
            f.write("\n\n")
    print(f"\n[done] Saved {len(summaries)} summaries to {SUMMARIES_FILE}")


# ─────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────
if __name__ == "__main__":
    jobs_file = sys.argv[1] if len(sys.argv) > 1 else JOBS_FILE

    if not Path(jobs_file).exists():
        print(f"[error] File not found: {jobs_file}")
        print(f"        Run scraper.py first, or pass a filename: uv run summarizer.py jobs_2026-03-05.txt")
        sys.exit(1)

    print(f"[summariser] Reading {jobs_file}...")
    jobs = parse_jobs_file(jobs_file)
    print(f"[summariser] Found {len(jobs)} job listings. Sending to Mistral...\n")

    summaries = summarise_jobs(jobs)
    save_summaries(summaries)
