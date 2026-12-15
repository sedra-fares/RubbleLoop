"""Shared HTTP client for the RubbleLoop backend."""

import json
import os

from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


DEFAULT_API_URL = "http://127.0.0.1:8000"


class APIError(RuntimeError):
    """Represent an API communication or response error."""

    def __init__(self, message, status_code=None, payload=None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class APIClient:
    """Read JSON responses from the RubbleLoop API."""

    def __init__(self, base_url=None, timeout=120):
        self.base_url = (
            base_url
            or os.getenv("RUBBLELOOP_API_URL")
            or DEFAULT_API_URL
        ).rstrip("/")

        self.timeout = timeout

    def get(self, path, params=None):
        """Perform a GET request and return decoded JSON."""

        return self._request("GET", path, params=params)

    def post(self, path, payload=None):
        """Send JSON to the backend."""
        return self._request("POST", path, payload=payload)

    def delete(self, path):
        """Delete a backend resource."""
        return self._request("DELETE", path)

    def _request(self, method, path, params=None, payload=None):
        url = f"{self.base_url}/{path.lstrip('/')}"

        if params:
            query = {
                key: value
                for key, value in params.items()
                if value is not None
            }

            if query:
                url += "?" + urlencode(query, doseq=True)

        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"

        request = Request(url, data=data, headers=headers, method=method)

        try:
            with urlopen(
                request,
                timeout=self.timeout,
            ) as response:
                return json.load(response)

        except HTTPError as error:
            payload = None
            try:
                payload = json.loads(
                    error.read().decode("utf-8")
                )

                detail = (
                    payload.get("detail")
                    if isinstance(payload, dict)
                    else None
                )

                if not isinstance(detail, str):
                    detail = f"HTTP {error.code}"

            except (ValueError, UnicodeError):
                detail = f"HTTP {error.code}"

            raise APIError(
                detail,
                status_code=error.code,
                payload=payload,
            ) from error

        except (URLError, OSError) as error:
            raise APIError(
                "Unable to connect to the RubbleLoop API."
            ) from error

        except (ValueError, UnicodeError) as error:
            raise APIError(
                "The API returned an invalid JSON response."
            ) from error

    def health(self):
        """Retrieve the backend health status."""

        return self.get("/health")

    def info(self):
        """Retrieve basic API information."""

        return self.get("/")

    def layers(self):
        """Retrieve approved vector layer availability."""

        return self.get("/layers")
