from src.email_sender import EmailSender

def main():
    mailer = EmailSender()
    html = """
    <h3>Audit Automator — Test Email</h3>
    <p>Aceasta este o probă de e-mail HTML. Dacă o vezi, SMTP este OK.</p>
    """
    ok = mailer.send_digest("[Audit Automator] Test Email", html)
    print("✅ Trimis" if ok else "❌ Eroare la trimitere")

if __name__ == "__main__":
    main()