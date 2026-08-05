import os
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import Header
from email.utils import formataddr # ADD THIS NEW IMPORT

import firebase_admin
from firebase_admin import credentials, auth

# --- CONFIGURATION ---
CREDENTIALS_FILE = 'serviceAccountKey.json'
QUIZ_URL = 'https://yknot.app'

def send_reminder_emails_with_gmail():
    """
    Fetches all users from Firebase and sends them a reminder
    email using a Gmail account and an App Password.
    """
    print("Initializing Firebase Admin SDK...")
    cred = credentials.Certificate(CREDENTIALS_FILE)
    # Check if the app is already initialized to avoid errors on re-runs
    if not firebase_admin._apps:
        firebase_admin.initialize_app(cred)

    try:
        gmail_address = os.environ.get('GMAIL_ADDRESS')
        gmail_app_password = os.environ.get('GMAIL_APP_PASSWORD')
        if not gmail_address or not gmail_app_password:
            raise ValueError("GMAIL_ADDRESS or GMAIL_APP_PASSWORD environment variables not set.")
        print("Gmail credentials loaded.")
    except Exception as e:
        print(f"Error loading credentials: {e}")
        return

    print("Fetching list of all users from Firebase Auth...")
    try:
        page = auth.list_users()
        total_users_emailed = 0
        
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
            server.login(gmail_address, gmail_app_password)
            print("Successfully logged into Gmail SMTP server.")

            while page:
                for user in page.users:
                    if user.email:
                        # --- THIS ENTIRE SECTION IS UPDATED FOR ROBUSTNESS ---
                        
                        # Print the data we are about to use for debugging
                        print(f"  > Preparing email for: {user.email} (Name: {user.display_name})")

                        message = MIMEMultipart("alternative")
                        
                        # Explicitly set the charset for the whole message
                        message.set_charset('utf-8')

                        subject_text = "Your Daily CAT Quiz is Ready! 🧠"
                        message["Subject"] = Header(subject_text, 'utf-8')
                        
                        # Use formataddr to safely handle From and To headers
                        message["From"] = formataddr(('Y-Knot Quiz', gmail_address))
                        message["To"] = formataddr((user.display_name or user.email, user.email))
                        
                        html_content = f"""
                        <html>
                            <body style="font-family: sans-serif; text-align: center; color: #333;">
                                <h2>Hi {user.display_name or 'there'},</h2>
                                <p>Just a friendly reminder that your daily VARC and QA quizzes are ready to be attempted.</p>
                                <p>Stay sharp and keep practicing!</p>
                                <a href="{QUIZ_URL}" style="background-color: #6366F1; color: white; padding: 15px 25px; text-decoration: none; border-radius: 8px; display: inline-block; margin-top: 20px;">
                                    Take Today's Quiz
                                </a>
                            </body>
                        </html>
                        """
                        # Attach body with explicit UTF-8 encoding
                        message.attach(MIMEText(html_content, "html", "utf-8"))
                        
                        try:
                            # Use send_message for better encoding handling
                            server.send_message(message)
                            total_users_emailed += 1
                        except Exception as e:
                            print(f"  > An error occurred sending email to {user.email}: {e}")
                
                page = page.get_next_page()

        print(f"\nScript finished. Successfully sent emails to {total_users_emailed} users.")

    except Exception as e:
        print(f"An error occurred: {e}")


if __name__ == '__main__':
    send_reminder_emails_with_gmail()