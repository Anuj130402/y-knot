import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime

# --- 1. CONFIGURATION (Loaded from Environment Variables for Security) ---
SERVICE_ACCOUNT_KEY_PATH = os.environ.get('FIREBASE_SERVICE_ACCOUNT_KEY', 'serviceAccountKey.json')

# Your Gmail address from which you want to send the email
SENDER_EMAIL = os.environ.get('SENDER_EMAIL', 'yknot2212@gmail.com')

# The 16-character App Password you generated from Google (set via env var!)
SENDER_APP_PASSWORD = os.environ.get('SENDER_APP_PASSWORD', '')
# ---------------------------------------------


# --- 2. DYNAMIC PDF PATH GENERATION ---
# Get today's date
today = datetime.now()
# Format the date as ddmmyyyy (e.g., 05082025)
date_str = today.strftime('%d%m%Y')
# Construct the filename and the full path
pdf_filename = f"{date_str}.pdf"
PDF_PATH = os.path.join('newsletter', pdf_filename)
# ---------------------------------------------


def initialize_firebase():
    """Initializes the Firebase Admin SDK."""
    try:
        cred = credentials.Certificate(SERVICE_ACCOUNT_KEY_PATH)
        # Check if the app is already initialized to prevent errors
        if not firebase_admin._apps:
            firebase_admin.initialize_app(cred)
        print("Firebase initialized successfully.")
        return firestore.client()
    except Exception as e:
        print(f"Error initializing Firebase: {e}")
        return None

def get_subscribers(db):
    """Fetches all documents from the 'subscribers' collection."""
    try:
        subscribers_ref = db.collection('subscribers')
        docs = subscribers_ref.stream()
        subscribers_list = [doc.to_dict() for doc in docs]
        print(f"Found {len(subscribers_list)} subscribers.")
        return subscribers_list
    except Exception as e:
        print(f"Error fetching subscribers: {e}")
        return []

def send_email(recipient_name, recipient_email):
    """Creates and sends an email with a PDF attachment."""
    
    msg = MIMEMultipart()
    msg['From'] = SENDER_EMAIL
    msg['To'] = recipient_email
    msg['Subject'] = f"Your Y-Knot Daily Newsletter is Here! ({today.strftime('%d %b, %Y')})"

    body = f"""
    Hi {recipient_name},

    Thank you for being a part of the Y-Knot community!

    Please find your daily newsletter for {today.strftime('%A, %d %B %Y')} attached.

    Best,
    The Y-Knot Team
    """
    msg.attach(MIMEText(body, 'plain'))

    try:
        with open(PDF_PATH, "rb") as f:
            part = MIMEApplication(f.read(), Name=os.path.basename(PDF_PATH))
        part['Content-Disposition'] = f'attachment; filename="{os.path.basename(PDF_PATH)}"'
        msg.attach(part)
    except FileNotFoundError:
        print(f"ERROR: PDF file not found at '{PDF_PATH}'. Email not sent to {recipient_email}.")
        return False
    except Exception as e:
        print(f"Error attaching PDF: {e}")
        return False

    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(SENDER_EMAIL, SENDER_APP_PASSWORD)
        server.send_message(msg)
        server.quit()
        print(f"Successfully sent email to {recipient_email}")
        return True
    except Exception as e:
        print(f"Failed to send email to {recipient_email}. Error: {e}")
        return False


def main():
    """Main function to run the newsletter sending process."""
    print(f"--- Starting Newsletter Script for {today.strftime('%Y-%m-%d')} ---")
    print(f"Attempting to send file: {PDF_PATH}")
    
    if not SENDER_APP_PASSWORD:
        print("ERROR: SENDER_APP_PASSWORD environment variable is not set. Exiting.")
        return

    db = initialize_firebase()
    if not db:
        return

    subscribers = get_subscribers(db)
    if not subscribers:
        print("No subscribers to email. Exiting.")
        return
        
    successful_sends = 0
    failed_sends = 0

    for subscriber in subscribers:
        if 'name' in subscriber and 'email' in subscriber:
            if send_email(subscriber['name'], subscriber['email']):
                successful_sends += 1
            else:
                failed_sends += 1
        else:
            print(f"Skipping a document because it's missing 'name' or 'email' fields: {subscriber}")
            failed_sends += 1
            
    print("\n--- Script Finished ---")
    print(f"Total emails sent successfully: {successful_sends}")
    print(f"Total emails failed: {failed_sends}")


if __name__ == '__main__':
    main()
