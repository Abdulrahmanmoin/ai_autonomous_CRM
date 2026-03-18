"""
Set up Gmail push notifications via Pub/Sub.

Run this after setting up Pub/Sub topic and subscription:
    python setup_gmail_watch.py

This tells Gmail to send push notifications to your Pub/Sub topic
whenever new emails arrive in your inbox.
"""

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request as GoogleAuthRequest
from googleapiclient.discovery import build

CREDENTIALS_PATH = "credentials/gmail_authorized.json"
PROJECT_ID = "hackathon-5-490019"
TOPIC_NAME = f"projects/{PROJECT_ID}/topics/gmail-notifications"


def main():
    creds = Credentials.from_authorized_user_file(
        CREDENTIALS_PATH,
        scopes=["https://www.googleapis.com/auth/gmail.modify"],
    )

    if creds.expired and creds.refresh_token:
        creds.refresh(GoogleAuthRequest())

    service = build("gmail", "v1", credentials=creds)

    result = service.users().watch(
        userId="me",
        body={
            "labelIds": ["INBOX"],
            "topicName": TOPIC_NAME,
            "labelFilterAction": "include",
        },
    ).execute()

    print("Gmail watch set up successfully!")
    print(f"  History ID: {result.get('historyId')}")
    print(f"  Expiration: {result.get('expiration')}")
    print("\nGmail will now push notifications to your Pub/Sub topic.")
    print("Send an email to your Gmail account to test it.")


if __name__ == "__main__":
    main()
