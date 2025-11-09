from src.logger import logger
import json
import importlib

def test_source(scraper_class, name):
    """Funcție helper pentru a testa o sursă"""
    logger.info(f"\n🔍 Testing {name} scraper...")
    scraper = scraper_class()
    
    try:
        reports = scraper.fetch_new_reports()
        
        if reports:
            logger.info(f"✅ Successfully fetched {len(reports)} reports from {name}")
            print(f"\n{'='*50}")
            print(f"📊 {name} - {len(reports)} rapoarte")
            print('='*50)
            
            # Afișăm doar primul raport pentru economie de spațiu
            if reports:
                report = reports[0]
                print(f"📄 Primul raport:")
                print(f"   Titlu: {report.title[:80]}...")
                print(f"   Data: {report.date.strftime('%Y-%m-%d') if report.date else 'N/A'}")
            
            return True
        else:
            logger.warning(f"⚠️ 0 rapoarte pentru {name}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Eroare {name}: {str(e)}")
        return False

def main():
    logger.info("="*80)
    logger.info("🎯 AUDIT AUTOMATOR - TEST FINAL: TOATE 12 SURSELE!")
    logger.info("="*80)
    
    # TOATE cele 12 surse
    modules = [
        ('gao', 'GAOScraper', 'GAO (US)'),
        ('ccomptes', 'CComptessScraper', 'Cour des comptes (FR)'),
        ('nik', 'NIKScraper', 'NIK (PL)'),
        ('eca', 'ECAScraper', 'ECA (EU)'),
        ('bundesrechnungshof', 'BundesrechnungshofScraper', 'Bundesrechnungshof (DE)'),
        ('nao', 'NAOScraper', 'NAO (UK)'),
        ('netherlands', 'NetherlandsScraper', 'Netherlands Court of Audit'),
        ('ccrek', 'CCREKScraper', 'CCREK (BE)'),
        ('swedish_nao', 'SwedishNAOScraper', 'Swedish NAO'),
        ('finland_nao', 'FinlandNAOScraper', 'Finland NAO'),
        ('denmark', 'DenmarkScraper', 'Rigsrevisionen (DK)'),
        ('greece', 'GreeceScraper', 'Hellenic Court of Audit')
    ]
    
    scrapers_to_test = []
    
    for module_name, class_name, display_name in modules:
        try:
            module = importlib.import_module(f'src.extractors.{module_name}')
            scraper_class = getattr(module, class_name)
            scrapers_to_test.append((scraper_class, display_name))
            logger.info(f"✓ Loaded {display_name}")
        except Exception as e:
            logger.warning(f"✗ Could not load {display_name}: {e}")
    
    print(f"\n🎯 TESTĂM TOATE {len(scrapers_to_test)} SURSE...")
    print("="*80)
    
    success_count = 0
    total_reports = 0
    
    for scraper_class, name in scrapers_to_test:
        if test_source(scraper_class, name):
            success_count += 1
    
    print("\n" + "="*80)
    print(f"🏆 REZULTAT FINAL: {success_count}/{len(scrapers_to_test)} SURSE FUNCȚIONEAZĂ")
    print("="*80)
    
    if success_count == 12:
        print("🎉🎉🎉 MISIUNE ÎNDEPLINITĂ! TOATE 12 SURSELE FUNCȚIONEAZĂ! 🎉🎉🎉")
    elif success_count >= 10:
        print("🚀 SUCCES MAJOR! 10+ surse funcționează!")
    elif success_count >= 8:
        print("✅ PROGRES EXCELENT! 8+ surse funcționează!")
    else:
        print("⚠️ În progres... Mai avem de lucru.")

if __name__ == "__main__":
    main()