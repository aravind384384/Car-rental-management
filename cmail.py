import smtplib
from email.message import EmailMessage

import config


def send_mail(to, subject, body):
    """Send a plain-text email via Gmail SMTP. Returns True on success.

    If mail credentials aren't configured, the message is printed to the console
    instead so registration still works in local development.
    """
    if not config.MAIL_USER or not config.MAIL_APP_PASSWORD:
        print(f"[mail disabled] To: {to} | {subject}\n{body}")
        return True
    try:
        msg = EmailMessage()
        msg["From"] = config.MAIL_USER
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)

        with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=15) as server:
            server.login(config.MAIL_USER, config.MAIL_APP_PASSWORD)
            server.send_message(msg)
        return True
    except Exception as e:
        print("Error while sending mail:", e)
        return False
