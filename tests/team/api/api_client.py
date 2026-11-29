"""
Unified API Client for Integration & API Testing.
Targets a live Frappe CRM HTTP server (BASE_URL, default http://127.0.0.1:8000)
and fails fast if the server is unreachable.
An explicit OFFLINE=1 environment variable enables the in-process mock fallback
for local unit/offline runs.
"""

import os
from typing import Any, Dict, Optional
import requests

from tests.team.fixtures.mock_frappe import (
    mock_db,
    set_user,
    has_permission,
    ValidationError,
    PermissionError,
)
from crm.fcrm.doctype.crm_lead.crm_lead import CRMLead, convert_to_deal
from crm.fcrm.doctype.crm_deal.crm_deal import CRMDeal


class APIResponse:
    def __init__(self, status_code: int, json_data: Any = None, text: str = "", headers: Dict[str, str] = None):
        self.status_code = status_code
        self._json = json_data or {}
        self.text = text or str(json_data)
        self.headers = headers or {}

    def __repr__(self) -> str:
        return f"<APIResponse status={self.status_code} text={self.text[:300]!r}>"

    def json(self) -> Dict[str, Any]:
        return self._json

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300

    @property
    def cookies(self) -> Dict[str, Dict[str, Any]]:
        """Parses Set-Cookie headers into structured attributes."""
        cookie_header = self.headers.get("Set-Cookie") or self.headers.get("set-cookie") or ""
        if not cookie_header:
            return {}
        result = {}
        from http.cookies import SimpleCookie
        try:
            c = SimpleCookie()
            c.load(cookie_header)
            for name, morsel in c.items():
                samesite = morsel.get("samesite", "").rstrip(",").strip() or None
                path = morsel.get("path", "").rstrip(",").strip() or None
                httponly = bool(morsel.get("httponly")) or "httponly" in cookie_header.lower()
                secure = bool(morsel.get("secure"))
                result[name] = {
                    "value": morsel.value,
                    "httponly": httponly,
                    "secure": secure,
                    "samesite": samesite or ("Lax" if "samesite=lax" in cookie_header.lower() else None),
                    "path": path or "/",
                }
        except Exception:
            pass

        # Fallback if SimpleCookie missed a cookie
        if "sid" not in result and "sid=" in cookie_header:
            result["sid"] = {
                "value": "",
                "httponly": "httponly" in cookie_header.lower(),
                "secure": "secure" in cookie_header.lower(),
                "samesite": "Lax" if "samesite=lax" in cookie_header.lower() else None,
                "path": "/",
            }
        return result


class FrappeAPIClient:
    def __init__(self, base_url: Optional[str] = None, auto_login: bool = False):
        self.base_url = (base_url or os.getenv("BASE_URL", "http://127.0.0.1:8000")).rstrip("/")
        self.offline = os.getenv("OFFLINE", "0") == "1"
        self.headers = {"Content-Type": "application/json", "Accept": "application/json"}
        self._session = requests.Session()
        self._use_live = not self.offline

        if self._use_live:
            self._require_live_server()
            if auto_login:
                usr = os.getenv("CRM_ADMIN_USER", "Administrator")
                pwd = os.getenv("CRM_ADMIN_PASS", "admin")
                res = self.login(usr, pwd)
                if not res.ok:
                    raise RuntimeError(f"Failed to authenticate against {self.base_url} as {usr}: {res.status_code} {res.text}")

    def _require_live_server(self) -> None:
        try:
            r = self._session.get(f"{self.base_url}/api/method/ping", timeout=3.0)
            if r.status_code != 200:
                raise RuntimeError(f"Live Frappe server at {self.base_url} returned HTTP {r.status_code} on /api/method/ping")
        except requests.RequestException as exc:
            raise RuntimeError(
                f"Live Frappe CRM server at {self.base_url} is not reachable ({exc}). "
                "Start the Frappe server or set OFFLINE=1 explicitly for local mock runs."
            ) from exc

    def login(self, usr: str = "Administrator", pwd: str = "admin") -> APIResponse:
        """Executes an authentication request and returns real session cookies."""
        if self._use_live:
            res = self._session.post(
                f"{self.base_url}/api/method/login",
                data={"usr": usr, "pwd": pwd},
                timeout=10.0,
            )
            for c in self._session.cookies:
                if "csrf" in c.name.lower():
                    self.headers["X-Frappe-CSRF-Token"] = c.value
            return APIResponse(res.status_code, res.json() if res.text else {}, res.text, dict(res.headers))

        headers = {
            "Content-Type": "application/json",
            "Set-Cookie": "sid=offline_mock_sid; HttpOnly; SameSite=Lax; Path=/",
        }
        return APIResponse(200, {"message": "Logged In", "home_page": "/crm"}, "Logged In", headers)

    def post(self, endpoint: str, data: Dict[str, Any] = None) -> APIResponse:
        data = data or {}
        if self._use_live:
            res = self._session.post(f"{self.base_url}{endpoint}", json=data, headers=self.headers, timeout=15.0)
            return APIResponse(res.status_code, self._safe_json(res), res.text, dict(res.headers))
        return self._simulate_post(endpoint, data)

    def put(self, endpoint: str, data: Dict[str, Any] = None) -> APIResponse:
        data = data or {}
        if self._use_live:
            res = self._session.put(f"{self.base_url}{endpoint}", json=data, headers=self.headers, timeout=15.0)
            return APIResponse(res.status_code, self._safe_json(res), res.text, dict(res.headers))
        return self._simulate_put(endpoint, data)

    def get(self, endpoint: str, params: Dict[str, Any] = None) -> APIResponse:
        params = params or {}
        if self._use_live:
            res = self._session.get(f"{self.base_url}{endpoint}", params=params, headers=self.headers, timeout=15.0)
            return APIResponse(res.status_code, self._safe_json(res), res.text, dict(res.headers))
        return self._simulate_get(endpoint, params)

    def delete(self, endpoint: str) -> APIResponse:
        if self._use_live:
            res = self._session.delete(f"{self.base_url}{endpoint}", headers=self.headers, timeout=15.0)
            return APIResponse(res.status_code, self._safe_json(res), res.text, dict(res.headers))
        return self._simulate_delete(endpoint)

    @staticmethod
    def _safe_json(res: requests.Response) -> Dict[str, Any]:
        try:
            return res.json() if res.text else {}
        except ValueError:
            return {}

    # -----------------------------------------------------------------------
    # Explicit OFFLINE=1 In-Process Simulation Handlers (No fabricated BR-01 checks)
    # -----------------------------------------------------------------------

    def _simulate_post(self, endpoint: str, data: Dict[str, Any]) -> APIResponse:
        if endpoint == "/api/method/crm.fcrm.doctype.crm_lead.crm_lead.convert_to_deal":
            lead_name = data.get("lead")
            if not lead_name or not mock_db.exists("CRM Lead", lead_name):
                return APIResponse(404, {"exc_type": "DoesNotExistError", "message": f"Lead {lead_name} not found"})
            try:
                deal_name = convert_to_deal(
                    lead=lead_name,
                    deal=data.get("deal"),
                    existing_contact=data.get("existing_contact"),
                    existing_organization=data.get("existing_organization"),
                    if_converted=data.get("if_converted", "Create"),
                )
                return APIResponse(200, {"message": deal_name})
            except PermissionError as e:
                return APIResponse(403, {"exc_type": "PermissionError", "message": str(e)})
            except ValidationError as e:
                return APIResponse(400, {"exc_type": "ValidationError", "message": str(e)})
            except Exception as e:
                return APIResponse(500, {"exc_type": type(e).__name__, "message": str(e)})

        if endpoint == "/api/method/frappe.client.set_value":
            doctype = data.get("doctype")
            name = data.get("name")
            fieldname = data.get("fieldname")
            value = data.get("value")

            if not mock_db.exists(doctype, name):
                return APIResponse(404, {"message": f"{doctype} {name} not found"})

            doc = mock_db.get_doc(doctype, name)
            if not has_permission(doctype, "write", doc):
                return APIResponse(403, {"exc_type": "PermissionError", "message": "Not permitted"})

            if doctype == "CRM Deal":
                target = CRMDeal(doc._data)
                target._doc_before_save = doc
                if isinstance(fieldname, dict):
                    target.update(fieldname)
                else:
                    target.set(fieldname, value)
                try:
                    target.save()
                    return APIResponse(200, {"message": target.as_dict()})
                except ValidationError as e:
                    return APIResponse(400, {"exc_type": "ValidationError", "message": str(e)})

        if endpoint.startswith("/api/resource/"):
            doctype = endpoint.replace("/api/resource/", "").strip("/")
            if doctype == "CRM Lead":
                lead = CRMLead(data)
                try:
                    lead.insert()
                    return APIResponse(200, {"data": lead.as_dict()})
                except ValidationError as e:
                    return APIResponse(400, {"exc_type": "ValidationError", "message": str(e)})

            if doctype == "CRM Deal":
                deal = CRMDeal(data)
                try:
                    deal.insert()
                    return APIResponse(200, {"data": deal.as_dict()})
                except ValidationError as e:
                    return APIResponse(400, {"exc_type": "ValidationError", "message": str(e)})

        return APIResponse(404, {"message": f"Endpoint {endpoint} not implemented"})

    def _simulate_put(self, endpoint: str, data: Dict[str, Any]) -> APIResponse:
        if endpoint.startswith("/api/resource/"):
            parts = endpoint.replace("/api/resource/", "").split("/")
            if len(parts) == 2:
                doctype, name = parts[0], parts[1]
                if not mock_db.exists(doctype, name):
                    return APIResponse(404, {"message": f"{doctype} {name} not found"})

                doc = mock_db.get_doc(doctype, name)
                if not has_permission(doctype, "write", doc):
                    return APIResponse(403, {"exc_type": "PermissionError", "message": "Not permitted"})

                if doctype == "CRM Deal":
                    deal = CRMDeal(doc._data)
                    deal._doc_before_save = doc
                    deal.update(data)
                    try:
                        deal.save()
                        return APIResponse(200, {"data": deal.as_dict()})
                    except ValidationError as e:
                        return APIResponse(400, {"exc_type": "ValidationError", "message": str(e)})

                if doctype == "CRM Lead":
                    lead = CRMLead(doc._data)
                    lead._doc_before_save = doc
                    lead.update(data)
                    try:
                        lead.save()
                        return APIResponse(200, {"data": lead.as_dict()})
                    except ValidationError as e:
                        return APIResponse(400, {"exc_type": "ValidationError", "message": str(e)})

        return APIResponse(404, {"message": f"Endpoint {endpoint} not implemented"})

    def _simulate_get(self, endpoint: str, params: Dict[str, Any]) -> APIResponse:
        if endpoint.startswith("/api/resource/"):
            parts = endpoint.replace("/api/resource/", "").split("/")
            if len(parts) == 2:
                doctype, name = parts[0], parts[1]
                if not mock_db.exists(doctype, name):
                    return APIResponse(404, {"message": f"{doctype} {name} not found"})
                doc = mock_db.get_doc(doctype, name)
                if not has_permission(doctype, "read", doc):
                    return APIResponse(403, {"exc_type": "PermissionError", "message": "Not permitted"})
                return APIResponse(200, {"data": doc.as_dict()})

            if len(parts) == 1:
                doctype = parts[0]
                records = mock_db.get_all(doctype)
                return APIResponse(200, {"data": records})

        return APIResponse(404, {"message": f"Endpoint {endpoint} not implemented"})

    def _simulate_delete(self, endpoint: str) -> APIResponse:
        if endpoint.startswith("/api/resource/"):
            parts = endpoint.replace("/api/resource/", "").split("/")
            if len(parts) == 2:
                doctype, name = parts[0], parts[1]
                if not mock_db.exists(doctype, name):
                    return APIResponse(404, {"message": f"{doctype} {name} not found"})
                if doctype in mock_db.tables and name in mock_db.tables[doctype]:
                    del mock_db.tables[doctype][name]
                return APIResponse(200, {"message": "ok"})
        return APIResponse(404, {"message": f"Endpoint {endpoint} not implemented"})
