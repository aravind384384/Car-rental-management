import os
import smtplib
from email.message import EmailMessage


def send_mail(to, subject, body):
    """Send an email through Gmail SMTP using credentials from the environment."""
    sender = os.environ.get("MAIL_USERNAME")
    app_password = os.environ.get("MAIL_APP_PASSWORD")
    if not sender or not app_password:
        # Dev fallback: print the mail instead of sending it
        print(f"[mail disabled] To: {to} | {subject} | {body}")
        return
    try:
        # SMTP_SSL already handles the secure connection
        server = smtplib.SMTP_SSL('smtp.gmail.com', 465)
        server.login(sender, app_password)

        msg = EmailMessage()
        msg["From"] = sender
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)

        server.send_message(msg)
        server.quit()

        print("Mail sent successfully")

    except Exception as e:
        print("Error while sending mail:", e)
