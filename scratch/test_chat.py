import sys
import os
import requests

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from backend.database.db import SessionLocal
from backend.models.models import User
from backend.services.auth_service import create_access_token

def test_chatbot():
    db = SessionLocal()
    user = db.query(User).first()
    if not user:
        print("No users found in database.")
        db.close()
        return

    # Generate token directly
    token = create_access_token(data={"sub": user.email})
    db.close()

    url = "http://127.0.0.1:5000/chat/"
    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "message": "Hi, I need to apply for leave.",
        "mode": "chatbot"
    }

    print(f"Testing chatbot as {user.email} ({user.role.value})...")
    print(f"Sending: {payload['message']}")
    
    try:
        response = requests.post(url, json=payload, headers=headers)
        if response.status_code == 200:
            data = response.json()
            print("\n✅ Success!")
            print(f"Bot Reply: {data.get('reply')}")
            print(f"Action Taken: {data.get('action_taken')}")
        else:
            print(f"\n❌ Failed with status code: {response.status_code}")
            print(response.text)
    except Exception as e:
        print(f"\n❌ Connection Error: {e}")

if __name__ == "__main__":
    test_chatbot()
