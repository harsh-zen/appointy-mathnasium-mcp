import os
import tempfile
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

import asyncio
import httpx

from . import support_queries
from .config import (
    APPOINTY_API_BASE_URL,
    APPOINTY_API_KEY,
    APPOINTY_TIMEOUT_SECONDS,
    DEFAULT_SUPPORT_USER_ID,
    GCP_CLUSTER_NAME,
    GCP_LOG_LOCATION,
    GCP_LOG_MAX_LIMIT,
    GCP_NAMESPACE,
    GCP_POD_APP_LABEL,
    GCP_PROJECT_ID,
    GOOGLE_APPLICATION_CREDENTIALS_JSON,
    MATHNASIUM_GROUP_ID,
    require_config,
)
from .errors import AppointyApiError, GcpLoggingError
from .queries import (
    GRAPHQL_APP_QUERY,
    GRAPHQL_FIND_GUARDIANS_QUERY,
    GRAPHQL_FIND_STUDENTS_QUERY,
    GRAPHQL_FIND_STUDENTS_QUERY_NO_GUARDIAN,
    GRAPHQL_STUDENT_DETAIL_QUERY,
    GRAPHQL_GUARDIAN_DETAIL_QUERY,
)

logging_v2 = None
logging_v2_import_error: Optional[Exception] = None


def _ensure_google_credentials_file() -> Optional[str]:
    if os.getenv("GOOGLE_APPLICATION_CREDENTIALS"):
        return os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    if not GOOGLE_APPLICATION_CREDENTIALS_JSON:
        return None

    credentials_path = os.path.join(tempfile.gettempdir(), "appointy_mathnasium_gcp_credentials.json")
    if not os.path.exists(credentials_path):
        with open(credentials_path, "w", encoding="utf-8") as handle:
            handle.write(GOOGLE_APPLICATION_CREDENTIALS_JSON)
        os.chmod(credentials_path, 0o600)
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = credentials_path
    return credentials_path


def _load_google_logging_client_module() -> Any:
    global logging_v2, logging_v2_import_error
    if logging_v2 is not None or logging_v2_import_error is not None:
        return logging_v2
    try:
        from google.cloud import logging_v2 as loaded_logging_v2

        logging_v2 = loaded_logging_v2
    except Exception as exc:  # pragma: no cover - dependency/config surfaced at tool runtime
        logging_v2_import_error = exc
        logging_v2 = None
    return logging_v2


def require_gcp_logging_config():
    missing = []
    _load_google_logging_client_module()
    if logging_v2 is None:
        if logging_v2_import_error:
            missing.append(f"google-cloud-logging dependency: {logging_v2_import_error}")
        else:
            missing.append("google-cloud-logging dependency")
    if not GCP_PROJECT_ID:
        missing.append("GCP_PROJECT_ID")
    if not GCP_LOG_LOCATION:
        missing.append("GCP_LOG_LOCATION")
    if not GCP_CLUSTER_NAME:
        missing.append("GCP_CLUSTER_NAME")
    if not GCP_NAMESPACE:
        missing.append("GCP_NAMESPACE")
    if not GCP_POD_APP_LABEL:
        missing.append("GCP_POD_APP_LABEL")
    if missing:
        return {
            "status": "failed",
            "error": "Missing required Google Cloud Logging configuration",
            "missing": missing,
        }
    return None

class AppointyClient:
    def __init__(self) -> None:
        self.base_url = APPOINTY_API_BASE_URL
        self.api_key = APPOINTY_API_KEY
        self.timeout = APPOINTY_TIMEOUT_SECONDS

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
    ) -> Any:
        error = require_config()
        if error:
            raise AppointyApiError(error["error"], payload=error)

        url = urljoin(f"{self.base_url}/", path.lstrip("/"))
        headers = {
            "x-api-key": self.api_key or "",
            "x-request-id": str(uuid.uuid4()),
            "accept": "application/json",
        }
        if json_body is not None:
            headers["content-type"] = "application/json"

        filtered_params = {}
        for key, value in (params or {}).items():
            if value is None:
                continue
            if isinstance(value, str) and not value.strip():
                continue
            filtered_params[key] = value

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.request(
                method,
                url,
                headers=headers,
                params=filtered_params or None,
                json=json_body,
            )

        content_type = response.headers.get("content-type", "").lower()
        parsed_payload: Any
        if "application/json" in content_type:
            try:
                parsed_payload = response.json()
            except Exception:
                parsed_payload = {"raw": response.text}
        else:
            parsed_payload = {"raw": response.text}

        if response.is_error:
            raise AppointyApiError(
                f"Appointy API error {response.status_code}",
                status_code=response.status_code,
                payload=parsed_payload,
            )
        return parsed_payload

    async def _graphql(
        self,
        *,
        query_id: str,
        query: str,
        variables: Dict[str, Any],
        company_id: Optional[str] = None,
        location_id: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> Any:
        resolved_company_id = company_id
        params: Dict[str, Any] = {
            "groupId": MATHNASIUM_GROUP_ID,
            "companyId": resolved_company_id,
            "locationId": location_id or None,
            "queryId": query_id,
            "userId": user_id or DEFAULT_SUPPORT_USER_ID or None,
        }
        body = {
            "id": query_id,
            "query": query,
            "variables": variables,
        }
        return await self._request("POST", "/graphql", params=params, json_body=body)

    async def find_guardians_graphql(
        self,
        *,
        parent_id: str,
        company_scope_id: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        location_ids: Optional[List[str]] = None,
        limit: int = 10,
    ) -> Any:
        return await self._graphql(
            query_id="FindGuardianQuery",
            query=GRAPHQL_FIND_GUARDIANS_QUERY,
            variables={
                "parent": parent_id,
                "first": max(1, min(limit, 100)),
                "firstName": first_name or None,
                "lastName": last_name or None,
                "email": email or None,
                "phone": phone or None,
                "locationIds": location_ids or None,
            },
            company_id=company_scope_id,
            location_id=location_ids[0] if location_ids else None,
        )

    async def get_guardian_students_detail_graphql(
        self,
        *,
        company_id: str,
        guardian_id: str,
        location_id: Optional[str] = None,
    ) -> Any:
        return await self._graphql(
            query_id="CustomerDetailQuery",
            query=GRAPHQL_GUARDIAN_DETAIL_QUERY,
            variables={"customerId": guardian_id},
            company_id=company_id,
            location_id=location_id,
        )

    async def find_students_graphql(
        self,
        *,
        parent_id: str,
        student_name: Optional[str] = None,
        guardian_id: Optional[str] = None,
        limit: int = 10,
        company_scope_id: Optional[str] = None,
        location_id: Optional[str] = None,
        after: Optional[str] = None,
    ) -> Any:
        if not guardian_id and not location_id:
            if not student_name:
                return {"data": {"students": {"edges": []}}}
            from .support_queries import STUDENT_SEARCH

            import base64
            import json

            rows = []
            name_parts = set(student_name.casefold().split())
            # Group search may encode JSON null for a full name. Search its
            # tokens before hydration; the domain layer verifies the full name.
            for term in dict.fromkeys([student_name, *student_name.split()]):
                payload = await self._graphql(
                    query_id="SupportRead", query=STUDENT_SEARCH,
                    variables={"g": MATHNASIUM_GROUP_ID, "q": term},
                )
                if payload.get("errors"):
                    raise AppointyApiError(
                        "Group student search failed", payload=payload["errors"]
                    )
                encoded = ((payload.get("data") or {}).get("mathnasiumSearchEntity") or {}).get("encodedData")
                decoded = json.loads(base64.b64decode(encoded)) if encoded else None
                if isinstance(decoded, list):
                    rows = [
                        row for row in decoded if isinstance(row, dict) and (
                            term == student_name or name_parts.issubset(
                                (" ".join(str(row.get(k) or "") for k in ("first_name", "last_name"))).casefold().split()
                            )
                        )
                    ]
                    if rows:
                        break
            edges = []
            seen = set()
            for row in rows:
                if not isinstance(row, dict):
                    continue
                sid = row.get("appointy_id") or ""
                if not isinstance(sid, str) or sid in seen or not sid.startswith(f"{MATHNASIUM_GROUP_ID}/"):
                    continue
                seen.add(sid)
                detail = await self.get_student_detail_graphql(
                    company_id="/".join(sid.split("/")[:2]), student_id=sid
                )
                if detail.get("errors"):
                    raise AppointyApiError(
                        "Student hydration failed", payload=detail["errors"]
                    )
                node = (detail.get("data") or {}).get("student")
                if node and node.get("id") == sid:
                    edges.append({"node": node})
                if len(edges) >= limit:
                    break
            return {"data": {"students": {"edges": edges}}, "_detailsHydrated": True}
        query = GRAPHQL_FIND_STUDENTS_QUERY if guardian_id else GRAPHQL_FIND_STUDENTS_QUERY_NO_GUARDIAN
        variables = {
            "parent": parent_id,
            "first": max(1, min(limit, 100)),
            "query": student_name or None,
            "after": after,
        }
        if guardian_id:
            variables["guardianId"] = guardian_id
        return await self._graphql(
            query_id="FindStudentQuery",
            query=query,
            variables=variables,
            company_id=company_scope_id,
            location_id=location_id,
        )

    async def get_student_detail_graphql(
        self,
        *,
        company_id: str,
        student_id: str,
        location_id: Optional[str] = None,
    ) -> Any:
        payload = await self._graphql(
            query_id="StudentDetailQuery",
            query=GRAPHQL_STUDENT_DETAIL_QUERY,
            variables={"id": student_id},
            company_id=company_id,
            location_id=location_id,
        )
        if payload.get("errors"):
            raise AppointyApiError(
                "Student detail read failed", payload=payload["errors"]
            )
        audit = await self._graphql(
            query_id="SupportRead",
            query=support_queries.STUDENT_TIMESTAMPS,
            variables={"id": student_id},
            company_id=company_id,
            location_id=location_id,
        )
        if not audit.get("errors") and (audit.get("data") or {}).get("student"):
            node = (payload.get("data") or {}).get("student")
            if node and node.get("id") == student_id:
                node.update(
                    {
                        k: v
                        for k, v in audit["data"]["student"].items()
                        if k in {"createdOn", "updatedOn"}
                    }
                )
        return payload

    async def get_companies(self, *, query: Optional[str] = None, limit: int = 50) -> Any:
        params: Dict[str, Any] = {
            "parent": MATHNASIUM_GROUP_ID,
            "view_mask": "default",
            "first": max(1, min(limit, 200)),
            "query": query or None,
        }
        return await self._request("GET", "/api/v1/companies", params=params)

    async def get_locations(self, *, query: Optional[str] = None, limit: int = 100) -> Any:
        params: Dict[str, Any] = {
            "parent": MATHNASIUM_GROUP_ID,
            "view_mask": "default",
            "first": max(1, min(limit, 300)),
            "query": query or None,
        }
        return await self._request("GET", "/api/v1/locations", params=params)

    async def get_group_context(self) -> Any:
        return await self._graphql(
            query_id="AppQuery",
            query=GRAPHQL_APP_QUERY,
            variables={},
            company_id=None,
            location_id=None,
        )


appointy = AppointyClient()


class GcpLoggingClient:
    def __init__(self) -> None:
        self.project_id = GCP_PROJECT_ID

    def _list_page_sync(
        self, *, filter_: str, limit: int, page_token: Optional[str], timeout: float
    ):
        _ensure_google_credentials_file()
        error = require_gcp_logging_config()
        if error:
            raise GcpLoggingError(error["error"], payload=error)
        from google.cloud.logging_v2.services.logging_service_v2 import (
            LoggingServiceV2Client,
        )
        from google.cloud.logging_v2.entries import StructEntry, TextEntry, ProtobufEntry

        client = LoggingServiceV2Client()
        try:
            pager = client.list_log_entries(
                request={
                    "resource_names": [f"projects/{self.project_id}"],
                    "filter": filter_,
                    "order_by": "timestamp desc",
                    "page_size": limit,
                    "page_token": page_token or "",
                },
                retry=None,
                timeout=timeout,
            )
            # Read one RPC response only. Iterating the pager would fetch every page.
            response = next(iter(pager.pages))
            entry_client = logging_v2.Client(project=self.project_id)
            entries = []
            for entry in response.entries:
                resource = type(entry).to_dict(
                    entry, preserving_proto_field_name=False, use_integers_for_enums=False
                )
                kind = StructEntry if "jsonPayload" in resource else TextEntry if "textPayload" in resource else ProtobufEntry
                entries.append(kind.from_api_repr(resource, entry_client))
            return entries, response.next_page_token or None
        finally:
            client.transport.close()

    async def list_page(
        self, *, filter_: str, limit: int, page_token=None, timeout: float = 20
    ):
        try:
            return await asyncio.to_thread(
                self._list_page_sync,
                filter_=filter_,
                limit=limit,
                page_token=page_token,
                timeout=timeout,
            )
        except GcpLoggingError:
            raise
        except Exception as exc:
            raise GcpLoggingError(f"Google Cloud Logging query failed: {exc}") from exc


gcp_logging = GcpLoggingClient()
