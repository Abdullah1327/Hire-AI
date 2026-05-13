"""
utils/api_client.py
Base API client for Streamlit frontend to communicate with FastAPI backend.
"""
import requests
import os
from typing import Dict, Any, Optional, List

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

class APIClient:
    def __init__(self, token: Optional[str] = None):
        self.base_url = BACKEND_URL
        self.headers = {}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    def post(self, endpoint: str, data: Optional[Dict] = None, files: Optional[Dict] = None, params: Optional[Dict] = None) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        try:
            if files:
                response = requests.post(url, files=files, data=data, params=params, headers=self.headers)
            else:
                response = requests.post(url, json=data, params=params, headers=self.headers)
            return self._handle_response(response)
        except Exception as e:
            return {"error": True, "message": f"Connection failed. Please ensure the backend server is running on {self.base_url}. Error: {str(e)}"}

    def get(self, endpoint: str, params: Optional[Dict] = None) -> Any:
        url = f"{self.base_url}{endpoint}"
        try:
            response = requests.get(url, params=params, headers=self.headers)
            return self._handle_response(response)
        except Exception as e:
            return {"error": True, "message": f"Connection failed. Please ensure the backend server is running on {self.base_url}. Error: {str(e)}"}

    def put(self, endpoint: str, data: Optional[Dict] = None, params: Optional[Dict] = None) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        try:
            response = requests.put(url, json=data, params=params, headers=self.headers)
            return self._handle_response(response)
        except Exception as e:
            return {"error": True, "message": f"Connection failed. Please ensure the backend server is running on {self.base_url}. Error: {str(e)}"}

    def delete(self, endpoint: str, params: Optional[Dict] = None) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        try:
            response = requests.delete(url, params=params, headers=self.headers)
            return self._handle_response(response)
        except Exception as e:
            return {"error": True, "message": f"Connection failed. Please ensure the backend server is running on {self.base_url}. Error: {str(e)}"}

    def _handle_response(self, response: requests.Response) -> Any:
        try:
            response.raise_for_status()
            if response.status_code == 204:
                return {}
            return response.json()
        except requests.exceptions.HTTPError as e:
            try:
                error_detail = response.json().get("detail", str(e))
            except:
                error_detail = str(e)
            return {"error": True, "message": error_detail}
        except Exception as e:
            return {"error": True, "message": str(e)}
