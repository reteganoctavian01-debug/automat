from src.pdf_processor import PDFProcessor
from src.logger import logger
import json

def test_pdf_processor():
    """Test complet pentru PDF Processor cu URL-uri reale din scraper-ele noastre"""
    
    processor = PDFProcessor()
    
    # URL-uri de test - vom încerca cu câteva PDF-uri reale
    test_urls = [
        # Teste cu diferite tipuri de PDF-uri
        "https://www.gao.gov/assets/gao-25-107450.pdf",  # GAO - probabil digital
        "https://www.bundesrechnungshof.de/en/testatpdf.pdf",  # Bundesrechnungshof - test
        # Adaugă alte URL-uri de test aici
    ]
    
    print("🧪 TESTARE PDF PROCESSOR")
    print("="*60)
    
    for i, url in enumerate(test_urls, 1):
        print(f"\n📄 Test #{i}: {url}")
        print("-"*60)
        
        success, text, needs_ocr = processor.process_pdf_url(url)
        
        if success:
            if needs_ocr:
                print("✅ PDF descărcat - ⚠️ NECESITĂ OCR (scanat)")
            else:
                print(f"✅ PDF procesat cu succes - Text extras: {len(text)} caractere")
                if text:
                    print(f"📝 Preview text: {text[:200]}...")
        else:
            print("❌ Procesare eșuată")
    
    # Statistici finale
    stats = processor.get_download_stats()
    print(f"\n📊 STATISTICI:")
    print(f"   Fișiere procesate: {stats['files_count']}")
    print(f"   Spațiu total: {stats['total_size_mb']} MB")
    
    # Cleanup
    processor.cleanup_all_downloads()
    print("\n🧹 Cleanup completat")

def test_with_real_scraped_reports():
    """Test cu rapoarte reale din scraper-ele noastre"""
    
    # Importă unul din scraper-ele noastre
    from src.extractors.gao import GAOScraper
    
    processor = PDFProcessor()
    scraper = GAOScraper()
    
    print("🔍 TESTARE CU RAPOARTE REALE GAO")
    print("="*60)
    
    # Obține primele 3 rapoarte
    reports = scraper.fetch_new_reports()[:3]
    
    for i, report in enumerate(reports, 1):
        print(f"\n📄 Raport #{i}: {report.title[:50]}...")
        print(f"URL raport: {report.url}")
        
        # GAO folosește un pattern predictibil pentru PDF-uri
        # Extragem ID-ul din URL și construim URL-ul PDF
        if "/products/gao-" in report.url:
            pdf_id = report.url.split("/products/")[1]
            pdf_url = f"https://www.gao.gov/assets/{pdf_id}.pdf"
            
            print(f"PDF URL generat: {pdf_url}")
            
            success, text, needs_ocr = processor.process_pdf_url(pdf_url)
            
            if success:
                report.mark_pdf_processed(True, text, needs_ocr)
                
                if needs_ocr:
                    print("⚠️ PDF scanat - necesită OCR")
                else:
                    print(f"✅ Text extras: {len(text)} caractere")
                    print(f"📝 Preview: {text[:150]}...")
            else:
                report.mark_pdf_processed(False, "", False, "Download failed")
                print("❌ Procesare eșuată")
        else:
            print("⚠️ Pattern URL necunoscut - skip")
    
    # Afișează statistici finale
    processed_count = sum(1 for r in reports if r.pdf_processed)
    digital_count = sum(1 for r in reports if r.has_extractable_text())
    ocr_count = sum(1 for r in reports if r.needs_ocr)
    
    print(f"\n📊 REZULTATE:")
    print(f"   Rapoarte procesate: {processed_count}/{len(reports)}")
    print(f"   PDF-uri digitale: {digital_count}")
    print(f"   PDF-uri scanate (OCR): {ocr_count}")
    
    # Salvează rezultatele
    with open("test_pdf_results.json", "w", encoding="utf-8") as f:
        results = [r.to_dict() for r in reports]
        json.dump(results, f, indent=2, ensure_ascii=False)
    
    print("💾 Rezultate salvate în test_pdf_results.json")
    
    # Cleanup
    processor.cleanup_all_downloads()

if __name__ == "__main__":
    # Rulează testele
    test_with_real_scraped_reports()