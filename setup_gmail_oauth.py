"""
One-time setup script to authorize Gmail API access.

Run this once:
    python setup_gmail_oauth.py

It will open your browser for Google login. After authorizing,
it saves the credentials to credentials/gmail_authorized.json.
Then update .env:
    GMAIL_CREDENTIALS_PATH=credentials/gmail_authorized.json
"""

import os
import json
from google_auth_oauthlib.flow import InstalledAppFlow

CLIENT_SECRET_PATH = (
    "credentials/client_secret_452957560719-8jo5lgckpf46te67tjhdn7c1ju6sjg0p"
    ".apps.googleusercontent.com.json"
)
OUTPUT_PATH = "credentials/gmail_authorized.json"
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


def main():
    if not os.path.exists(CLIENT_SECRET_PATH):
        print(f"ERROR: Client secret file not found at: {CLIENT_SECRET_PATH}")
        print("Download it from Google Cloud Console > APIs & Services > Credentials")
        return

    print("Opening browser for Google authorization...")
    print("Sign in with the Gmail account you want to use for sending/receiving.\n")

    flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRET_PATH, scopes=SCOPES)
    creds = flow.run_local_server(port=0)

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w") as f:
        f.write(creds.to_json())

    print(f"\nCredentials saved to: {OUTPUT_PATH}")
    print("\nNow update your .env file:")
    print(f"    GMAIL_CREDENTIALS_PATH={OUTPUT_PATH}")
    print("\nDone! You can now use the Gmail channel.")


if __name__ == "__main__":
    main()
