import os
import json
import time
import random
import importlib
from datetime import datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Tuple, Dict
from dataclasses import dataclass

from src.logger import logger
from src.scraper import Report
from src.deduplicator import Deduplicator
from src.pdf_resolver import PdfURLResolver
from src.pdf_processor import PDFProcessor
from src.llm_processor import LLMProcessor
from src.ro_citations import ROCitationFinder
from src.report_formatter import ReportFormatter

# ================== CONFIG ==================
MAX_PER_SOURCE = int(os.getenv("MAX_PER_SOURCE", "3"))
MAX_LLM_PER_RUN = int(os.getenv("MAX_LLM_PER_RUN", "999999"))
THROTTLE_PER_REPORT = (1.0, 2.0)
MAX_WORKERS = int(os.getenv("MAX_WORKERS", "4"))
# ============================================

@dataclass
class ProcessingCache:
    pdf_cache: Dict[str, Tuple[bool, str, bool]] = None
    llm_cache: Dict[str, Dict] = None
    
    def __init__(self):
        self.pdf_cache = {}
        self.llm_cache = {}

SOURCES = [
    ("src.extractors.gao", "GAOScraper", "GAO (US)"),
    ("src.extractors.ccomptes", "CComptessScraper", "Cour des comptes (FR)"),
    ("src.extractors.nik", "NIKScraper", "NIK (PL)"),
    ("src.extractors.eca", "ECAScraper", "ECA (EU)"),
    ("src.extractors.bundesrechnungshof", "BundesrechnungshofScraper", "Bundesrechnungshof (DE)"),
    ("src.extractors.nao", "NAOScraper", "NAO (UK)"),
    ("src.extractors.netherlands", "NetherlandsScraper", "Netherlands Court of Audit"),
    ("src.extractors.ccrek", "CCREKScraper", "CCREK (BE)"),
    ("src.extractors.swedish_nao", "SwedishNAOScraper", "Swedish NAO"),
    ("src.extractors.finland_nao", "FinlandNAOScraper", "Finland NAO"),
    ("src.extractors.denmark", "DenmarkScraper", "Rigsrevisionen (DK)"),
    ("src.extractors.greece", "GreeceScraper", "Hellenic Court of Audit"),
]

class OptimizedProcessor:
    def __init__(self):
        self.cache = ProcessingCache()
        self.dedup = Deduplicator()
        self.resolver = PdfURLResolver()
        self.pdf = PDFProcessor()
        self.formatter = ReportFormatter()
        self.llm = None
        self.finder = None
        self.sheet = None
        self.mailer = None
        self._init_components()
    
    def _init_components(self):
        try:
            self.llm = LLMProcessor()
            logger.info(f"LLM Processor initialized with model: {self.llm.model}")
        except Exception as e:
            logger.error(f"LLM init failed: {e}")
        
        try:
            self.finder = ROCitationFinder("data/ro_sources/ccr/index.jsonl")
            if not self.finder.available:
                logger.warning("CCR finder not available")
        except Exception as e:
            logger.warning(f"CCR finder init failed: {e}")
        
        self.sheet, self.mailer = self._load_optional_clients()
    
    def _load_optional_clients(self):
        sheet = None
        try:
            from src.google_sheets import GoogleSheetsClient
            sheet = GoogleSheetsClient()
            logger.info("Google Sheets client ready.")
        except Exception as e:
            logger.warning(f"Google Sheets disabled: {e}")

        mailer = None
        try:
            from src.email_sender import EmailSender
            mailer = EmailSender()
            logger.info("Email sender ready.")
        except Exception as e:
            logger.warning(f"Email disabled: {e}")

        return sheet, mailer

    def _process_pdf_cached(self, pdf_url: str) -> Tuple[bool, str, bool]:
        if pdf_url in self.cache.pdf_cache:
            return self.cache.pdf_cache[pdf_url]
        result = self.pdf.process_pdf_url(pdf_url)
        self.cache.pdf_cache[pdf_url] = result
        return result

    def _process_with_llm(self, r: Report):
        cache_key = f"{r.title}_{r.pdf_url}"
        if cache_key in self.cache.llm_cache:
            cached = self.cache.llm_cache[cache_key]
            r.summary = cached['summary']
            r.bullets_json = cached['bullets_json']
            r.figures_json = cached['figures_json']
            r.compare_ro_text = cached['compare_ro_text']
            r.citations_json = cached['citations_json']
            return

        s = self.llm.summarize_report(r.pdf_text)
        r.summary = s.get("summary_text", "")
        r.bullets_json = json.dumps(s.get("bullets", []), ensure_ascii=False)
        r.figures_json = json.dumps(s.get("figures", []), ensure_ascii=False)

        ccr_candidates = []
        if self.finder and self.finder.available:
            query = f"{r.title}\n{r.summary}" if r.summary else r.title
            ccr_candidates = self.finder.search(query, top_k=3) or []

        social = self.llm.compare_social_ro(
            r.summary,
            meta={"source": r.source, "title": r.title},
            evidence=ccr_candidates
        )

        block = [
            social.get("title", ""),
            social.get("paragraph_1", ""),
            social.get("paragraph_2", ""),
            social.get("paragraph_3", ""),
            " ".join(social.get("hashtags", []))
        ]
        r.compare_ro_text = "\n\n".join([x for x in block if x])
        citations = social.get("citations", []) or ccr_candidates
        r.citations_json = json.dumps(citations, ensure_ascii=False)

        self.cache.llm_cache[cache_key] = {
            'summary': r.summary,
            'bullets_json': r.bullets_json,
            'figures_json': r.figures_json,
            'compare_ro_text': r.compare_ro_text,
            'citations_json': r.citations_json
        }

    def process_report_batch(self, reports: List[Report]) -> Tuple[List, List]:
        new_rows = []
        emailed_reports = []
        processed_pdf_urls = set()
        
        for r in reports:
            try:
                initial_key = self.dedup.key_for(r.title, r.url, r.pdf_url)
                if self.dedup.is_duplicate_key(initial_key):
                    logger.debug(f"Skipping duplicate: {r.title}")
                    continue

                r.pdf_url = self.resolver.resolve(r.source, r.url, r.pdf_url)

                dedup_key = self.dedup.key_for(r.title, r.url, r.pdf_url)

                if r.pdf_url and r.pdf_url in processed_pdf_urls:
                    logger.debug(f"Skipping already processed PDF: {r.pdf_url}")
                    row = self._create_empty_row(r)
                    self.dedup.mark_key(dedup_key)
                    new_rows.append(row)
                    emailed_reports.append(r)
                    continue

                if r.pdf_url:
                    ok, text, needs_ocr = self._process_pdf_cached(r.pdf_url)
                    if ok and not needs_ocr and text:
                        r.mark_pdf_processed(True, text, False, "")
                        if self.llm:
                            self._process_with_llm(r)
                    elif ok and needs_ocr:
                        r.mark_pdf_processed(True, "", True, "")
                    else:
                        r.mark_pdf_processed(False, "", False, "pdf_download_or_extract_failed")
                else:
                    r.mark_pdf_processed(False, "", False, "no_pdf_found")

                formatted = self.formatter.format_report(r.source, r.title, r.summary)
                if not formatted:
                    logger.debug(f"Skipping formatted duplicate: {r.title}")
                    self.dedup.mark_key(dedup_key)
                    continue
                r.title = formatted["title"]
                r.summary = formatted["summary"]
                r.hashtags = formatted["hashtags"]

                row = self._create_full_row(r)
                self.dedup.mark_key(dedup_key)
                new_rows.append(row)
                emailed_reports.append(r)

                processed_pdf_urls.add(r.pdf_url)

            except Exception as e:
                logger.error(f"Error processing report '{(r.title or '')[:80]}': {e}")
            
            time.sleep(random.uniform(*THROTTLE_PER_REPORT))

        return new_rows, emailed_reports

    def _create_empty_row(self, r: Report) -> List:
        return [
            datetime.utcnow().isoformat(), r.source or "", r.title or "", r.url or "",
            r.pdf_url or "", "ro", "", "[]", "[]", False,
            "", "[]", "pending"
        ]

    def _create_full_row(self, r: Report) -> List:
        return [
            datetime.utcnow().isoformat(),
            r.source or "",
            r.title or "",
            r.url or "",
            r.pdf_url or "",
            "ro",
            r.summary or "",
            r.bullets_json or "[]",
            r.figures_json or "[]",
            True if r.needs_ocr else False,
            r.compare_ro_text or "",
            r.citations_json or "[]",
            "pending"
        ]

def import_scrapers():
    loaded = []
    for module_name, class_name, display_name in SOURCES:
        try:
            module = importlib.import_module(module_name)
            cls = getattr(module, class_name)
            loaded.append((cls, display_name))
            logger.info(f"✓ Loaded {display_name}")
        except Exception as e:
            logger.warning(f"✗ Could not load {display_name}: {e}")
    return loaded

def scrape_sources_parallel(scrapers, limit_per_source=3):
    all_reports = []
    source_status = {}

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {}
        for cls, display in scrapers:
            future = executor.submit(_fetch_from_source_with_status, cls, display, limit_per_source)
            futures[future] = display

        for future in as_completed(futures):
            display = futures[future]
            try:
                result = future.result()
                reports = result["reports"]
                all_reports.extend(reports)
                source_status[display] = {
                    "status": result["status"],
                    "error": result.get("error"),
                    "url": result.get("url", "")
                }
            except Exception as e:
                logger.error(f"Unexpected error for {display}: {e}")
                source_status[display] = {
                    "status": "error",
                    "error": str(e),
                    "url": getattr(cls(), 'base_url', '') if hasattr(cls(), 'base_url') else ''
                }

    return all_reports, source_status

def _fetch_from_source_with_status(cls, display: str, limit: int) -> dict:
    try:
        scraper = cls()
        url = getattr(scraper, 'base_url', '')
        reports = scraper.fetch_new_reports()
        if not reports:
            return {"reports": [], "status": "no_reports", "url": url}
        return {"reports": reports[:limit], "status": "success", "url": url}
    except Exception as e:
        url = getattr(cls(), 'base_url', '') if hasattr(cls(), 'base_url') else ''
        return {"reports": [], "status": "error", "error": str(e), "url": url}

def _esc_html(s: str) -> str:
    try:
        return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    except Exception:
        return s

def compile_email_body(reports: List[Report], source_status: dict) -> str:
    parts = []

    if reports:
        items_html = []
        
        for r in reports:
            full_content = r.compare_ro_text.strip() if r.compare_ro_text else ""
            if not full_content or full_content == "Raport de audit":
                summary = r.summary.strip() if r.summary else "Conținut indisponibil."
                if len(summary) < 50:
                    summary = "Acest raport de audit public necesită analiză manuală. Vezi PDF pentru detalii."
                full_content = summary

            # 🔹 FILTRARE - sărim peste rapoartele care necesită analiză manuală
            if "necesită analiză manuală" in full_content:
                continue

            item_html = f"""
            <li style="margin-bottom:24px; padding-bottom:16px; border-bottom:1px solid #eee;">
                <div style="font-size:18px; font-weight:bold; color:#2c3e50; margin-bottom:8px;">
                    {r.source or 'Sursă necunoscută'}
                </div>
                <h3 style="margin:8px 0; font-size:16px;">
                    <a href="{r.url}" style="color:#1a73e8; text-decoration:none;">{_esc_html(r.title)}</a>
                </h3>
                <div style="font-size:13px; color:#666; margin:6px 0;">
                    PDF: {_esc_html(r.pdf_url) if r.pdf_url else 'n/a'} | OCR necesar: {'Da' if r.needs_ocr else 'Nu'}
                </div>
                <div style="margin-top:12px; line-height:1.6; white-space:pre-wrap; font-family:system-ui, sans-serif;">
                    {_esc_html(full_content)}
                </div>
            </li>
            """
            items_html.append(item_html)
        
        # Calculăm numărul real de rapoarte afișate
        displayed_count = len(items_html)
        
        if displayed_count > 0:
            parts.append(f"""
            <h2 style="color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px;">
                Rapoarte noi ({displayed_count})
            </h2>
            <ul style="list-style-type: none; padding-left: 0;">
                {"".join(items_html)}
            </ul>
            """)
        else:
            # Nu mai menționăm nimic despre rapoartele excluse
            parts.append("<p><strong>Nu sunt rapoarte noi de afișat.</strong></p>")
    else:
        parts.append("<p><strong>Nicio noutate din sursele cu rapoarte disponibile.</strong></p>")

    if source_status:
        status_html = []
        for source_name, info in source_status.items():
            url = info.get("url", "#")
            if info["status"] == "error":
                status_html.append(
                    f'<li style="color:#e74c3c;">❌ <strong>{source_name}</strong>: '
                    f'Nu a putut fi accesat. <a href="{url}" style="color:#e74c3c;">{url}</a> '
                    f'(Eroare: {info.get("error", "N/A")[:100]}...)</li>'
                )
            elif info["status"] == "no_reports":
                status_html.append(
                    f'<li style="color:#f39c12;">🟡 <strong>{source_name}</strong>: '
                    f'Fără rapoarte noi. <a href="{url}" style="color:#f39c12;">{url}</a></li>'
                )
            else:  # success
                reports_from_source = [r for r in reports if r.source == source_name]
                if reports_from_source:
                    status_html.append(
                        f'<li style="color:#27ae60;">✅ <strong>{source_name}</strong>: {len(reports_from_source)} raport(e)</li>'
                    )
                else:
                    status_html.append(
                        f'<li style="color:#f39c12;">⚠️ <strong>{source_name}</strong>: '
                        f'Rapoarte găsite, dar excluse (duplicate/OCR/eroare). <a href="{url}">link</a></li>'
                    )
        
        parts.append(f"""
        <h3 style="margin-top:30px; color:#2c3e50;">Stare surse ({len(source_status)})</h3>
        <ul style="font-size:14px;">
            {"".join(status_html)}
        </ul>
        """)

    return f"""
    <div style="font-family: Arial, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px;">
        {"".join(parts)}
        <p style="margin-top: 30px; color: #7f8c8d; font-size: 14px;">
            Vezi Google Sheet pentru detalii complete.
        </p>
    </div>
    """

def save_results_batch(sheet, new_rows: List, emailed_reports: List) -> bool:
    if not new_rows:
        logger.info("No new rows to write.")
        return False
    
    if sheet is not None:
        try:
            sheet.append_rows(new_rows)
            logger.info(f"Wrote {len(new_rows)} rows to sheet.")
            return True
        except Exception as e:
            logger.error(f"Sheet write failed: {e}")
            _save_local_fallback(new_rows)
    else:
        _save_local_fallback(new_rows)
    return False

def _save_local_fallback(rows: List):
    Path("out").mkdir(exist_ok=True)
    fname = f"out/reports_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
    with open(fname, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2, ensure_ascii=False)
    logger.info(f"Saved {len(rows)} rows locally to {fname}.")

def main():
    logger.info("=== Daily run started ===")
    
    processor = OptimizedProcessor()
    scrapers = import_scrapers()
    
    reports, source_status = scrape_sources_parallel(scrapers, limit_per_source=MAX_PER_SOURCE)
    logger.info(f"Collected {len(reports)} candidate reports.")
    
    new_rows, emailed_reports = processor.process_report_batch(reports)
    
    wrote_to_sheets = save_results_batch(processor.sheet, new_rows, emailed_reports)
    
    if processor.mailer:
        try:
            html_body = compile_email_body(emailed_reports, source_status)
            
            # 🔹 Numărăm doar rapoartele cu conținut real pentru subiect
            reports_with_content = [
                r for r in emailed_reports 
                if not (r.summary and "necesită analiză manuală" in r.summary) and
                   not (r.compare_ro_text and "necesită analiză manuală" in r.compare_ro_text)
            ]
            
            subject = f"[Audit Digest] {len(reports_with_content)} rapoarte noi — {datetime.utcnow().date().isoformat()}"
            
            if processor.mailer.send_digest(subject, html_body):
                logger.info("Email digest sent.")
                if wrote_to_sheets and processor.sheet:
                    processor.sheet.update_email_status_last_n(len(new_rows), "sent")
        except Exception as e:
            logger.error(f"Email operations failed: {e}")
    
    try:
        processor.pdf.cleanup_all_downloads()
    except Exception as e:
        logger.warning(f"Cleanup failed: {e}")
    
    logger.info("=== Daily run finished ===")

if __name__ == "__main__":
    main()