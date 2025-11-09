from src.pdf_processor import PDFProcessor
from src.llm_processor import LLMProcessor
from src.logger import logger

def main():
    # 1) Ia un PDF GAO de test (digital)
    test_pdf = "https://www.gao.gov/assets/gao-25-107450.pdf"
    pdf = PDFProcessor()
    ok, text, needs_ocr = pdf.process_pdf_url(test_pdf)
    if not ok or needs_ocr or not text:
        print("Nu am putut obține text digital din PDF-ul de test.")
        return

    # 2) Rezumat LLM #1
    llm = LLMProcessor()
    s = llm.summarize_report(text)
    print("\n=== SUMAR LLM #1 ===")
    print(s["summary_text"][:800], "...\n")
    print("Bullets:", s.get("bullets", []))

    # 3) Social + comparație România LLM #2
    social = llm.compare_social_ro(s["summary_text"], meta={"source": "GAO (US)"})
    print("\n=== SOCIAL POST (FB/TikTok) ===")
    print(f"TITLU: {social['title']}\n")
    print(social["paragraph_1"], "\n")
    print(social["paragraph_2"], "\n")
    print(social["paragraph_3"], "\n")
    print("Hashtags:", " ".join(social["hashtags"]))
    print("Citations:", social["citations"])

    # Cleanup
    pdf.cleanup_all_downloads()

if __name__ == "__main__":
    main()