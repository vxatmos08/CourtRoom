"""Record the sample brief: run the real checks against CourtListener once and save the report.

Usage: .venv/Scripts/python.exe scripts/record_sample.py
Needs COURTLISTENER_API_TOKEN in .env.local. Writes app/sample_brief.json.
"""
import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.brief import check_brief  # noqa: E402
from app.config import ROOT, Settings  # noqa: E402
from app.courtlistener import CourtListener  # noqa: E402

BRIEF = (ROOT / 'scripts' / 'sample_brief.txt').read_text(encoding='utf-8').strip()
NOTE = ('Sample brief written for this demo. Several of its citations are the ones the court in Mata v. Avianca, Inc. '
        '(S.D.N.Y. 2023) found to be invented. Results were recorded from CourtListener; they are not re-checked live.')


async def main():
    token = Settings().courtlistener_api_token.get_secret_value()
    async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=8), trust_env=False,
                                 headers={'User-Agent': 'CourtRoom/0.4 (citation checker)'}) as client:
        report = await check_brief(BRIEF, CourtListener(client, token))
    report.origin, report.note = 'sample', NOTE
    (ROOT / 'app' / 'sample_brief.json').write_text(report.model_dump_json(indent=1), encoding='utf-8')
    for citation in report.citations:
        print(citation.id, citation.citation, citation.lookup, citation.verdict,
              citation.case.case_name if citation.case else '-', citation.name_check.verdict,
              citation.year_check.verdict, [quote.result.verdict for quote in citation.quotes])
    print(report.summary)


asyncio.run(main())
