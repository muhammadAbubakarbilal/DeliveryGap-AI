"""Read-only, fixed-origin provider clients. Remote text is always untrusted data."""

import math
import time
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote

import httpx


class IntegrationFailure(Exception):
    def __init__(self, message: str, *, revoked: bool = False) -> None:
        super().__init__(message)
        self.revoked = revoked


def wait_for_retry(attempt: int, retry_after: str | None = None) -> None:
    if attempt == 2:
        raise IntegrationFailure("External service is unavailable; retry synchronization later")
    delay = float(2**attempt)
    if retry_after:
        try:
            requested = float(retry_after)
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(retry_after)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=UTC)
                requested = (retry_at - datetime.now(UTC)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                requested = delay
        if math.isfinite(requested):
            delay = max(0, requested)
    if delay > 10:
        raise IntegrationFailure("External rate limit requires a later sync")
    time.sleep(delay)


class RemoteClient:
    def __init__(self, token: str, guard: Callable[[], bool] = lambda: True) -> None:
        self.token, self.guard = token, guard

    def request(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        with httpx.Client(timeout=20, follow_redirects=False) as client:
            for attempt in range(3):
                if not self.guard():
                    raise IntegrationFailure("Integration access changed; synchronize again")
                try:
                    with client.stream(
                        "GET",
                        url,
                        params=params,
                        headers={
                            "Authorization": f"Bearer {self.token}",
                            "Accept": "application/json",
                        },
                    ) as response:
                        if response.status_code in (401, 403):
                            raise IntegrationFailure(
                                "External access is unavailable; reconnect or check permissions",
                                revoked=True,
                            )
                        if response.status_code == 404:
                            raise IntegrationFailure("External record is missing or inaccessible")
                        if response.status_code == 429 or response.status_code >= 500:
                            wait_for_retry(attempt, response.headers.get("Retry-After"))
                            continue
                        if response.status_code != 200:
                            raise IntegrationFailure("External service rejected the read request")
                        content = bytearray()
                        for chunk in response.iter_bytes():
                            content.extend(chunk)
                            if len(content) > 5_000_000:
                                raise IntegrationFailure(
                                    "External metadata response exceeds the size limit"
                                )
                        import json

                        value = json.loads(content)
                        if isinstance(value, list):
                            return {"values": value}
                        if not isinstance(value, dict):
                            raise IntegrationFailure("External service returned invalid metadata")
                        return value
                except httpx.TransportError:
                    pass
                except (httpx.HTTPError, ValueError):
                    raise IntegrationFailure("External service could not be read safely") from None
                wait_for_retry(attempt)
        raise IntegrationFailure("External read failed")

    def download(self, url: str, params: dict[str, str], maximum: int) -> bytes:
        for attempt in range(3):
            if not self.guard():
                raise IntegrationFailure("Integration access changed")
            try:
                with httpx.stream(
                    "GET",
                    url,
                    params=params,
                    headers={"Authorization": f"Bearer {self.token}"},
                    timeout=30,
                    follow_redirects=False,
                ) as response:
                    if response.status_code in (401, 403):
                        raise IntegrationFailure("Document access is unavailable", revoked=True)
                    if response.status_code == 429 or response.status_code >= 500:
                        wait_for_retry(attempt, response.headers.get("Retry-After"))
                        continue
                    if response.status_code != 200:
                        raise IntegrationFailure("Document download failed; retry synchronization")
                    content = bytearray()
                    for chunk in response.iter_bytes():
                        if not self.guard():
                            raise IntegrationFailure("Integration access changed")
                        content.extend(chunk)
                        if len(content) > maximum:
                            raise IntegrationFailure("Document exceeds the 10 MB import limit")
                    return bytes(content)
            except httpx.TransportError:
                pass
            except httpx.HTTPError:
                raise IntegrationFailure("Document download is unavailable") from None
            wait_for_retry(attempt)
        raise IntegrationFailure("Document download is unavailable")


def identifier(value: str) -> str:
    if (
        not value
        or len(value) > 150
        or any(
            c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
            for c in value
        )
    ):
        raise IntegrationFailure("Invalid external identifier")
    return quote(value, safe="")


class JiraClient(RemoteClient):
    def sites(self) -> list[dict[str, Any]]:
        return list(
            self.request("https://api.atlassian.com/oauth/token/accessible-resources").get(
                "values", []
            )
        )

    def root(self, site: str) -> str:
        return f"https://api.atlassian.com/ex/jira/{identifier(site)}/rest/api/3"

    def projects(self, site: str, start: int = 0) -> dict[str, Any]:
        return self.request(
            self.root(site) + "/project/search", {"startAt": start, "maxResults": 50}
        )

    def issues(
        self,
        site: str,
        project: str,
        page: str | None = None,
        updated_since: str | None = None,
    ) -> dict[str, Any]:
        if not project.isdigit():
            raise IntegrationFailure("Select a stable Jira project ID")
        jql = f"project = {project}"
        if updated_since:
            try:
                cursor = datetime.fromisoformat(updated_since.replace("Z", "+00:00"))
                if cursor.tzinfo is None:
                    cursor = cursor.replace(tzinfo=UTC)
                jql += f' AND updated >= "{cursor.astimezone(UTC).strftime("%Y-%m-%d %H:%M")}"'
            except ValueError as exc:
                raise IntegrationFailure("Stored Jira update cursor is invalid") from exc
        params: dict[str, Any] = {
            "jql": jql + " ORDER BY updated ASC, id ASC",
            "maxResults": 50,
            "fields": "summary,description,status,assignee,priority,duedate,"
            "issuetype,parent,issuelinks,updated,project",
        }
        if page:
            params["nextPageToken"] = page
        return self.request(self.root(site) + "/search/jql", params)

    def issue(self, site: str, issue: str) -> dict[str, Any]:
        return self.request(self.root(site) + f"/issue/{identifier(issue)}")

    def history(self, site: str, issue: str, kind: str, start: int = 0) -> dict[str, Any]:
        if kind not in {"comment", "changelog"}:
            raise IntegrationFailure("Unsupported Jira history")
        return self.request(
            self.root(site) + f"/issue/{identifier(issue)}/{kind}",
            {"startAt": start, "maxResults": 50},
        )


DRIVE_FIELDS = (
    "id,name,mimeType,version,modifiedTime,webViewLink,size,trashed,capabilities(canDownload)"
)


class DriveClient(RemoteClient):
    def files(self, page: str | None = None, folder: str | None = None) -> dict[str, Any]:
        query = "trashed = false"
        if folder:
            query += f" and '{identifier(folder)}' in parents"
        params = {
            "q": query,
            "pageSize": "50",
            "fields": f"nextPageToken,files({DRIVE_FIELDS})",
            "supportsAllDrives": "true",
            "includeItemsFromAllDrives": "true",
        }
        if page:
            params["pageToken"] = page
        return self.request("https://www.googleapis.com/drive/v3/files", params)

    def metadata(self, file: str) -> dict[str, Any]:
        result = self.request(
            f"https://www.googleapis.com/drive/v3/files/{identifier(file)}",
            {"fields": DRIVE_FIELDS, "supportsAllDrives": "true"},
        )
        if str(result.get("id")) != file:
            raise IntegrationFailure("Drive document identity did not match")
        if result.get("trashed"):
            raise IntegrationFailure("Selected Drive file is in trash")
        return result

    def content(self, metadata: dict[str, Any], maximum: int) -> tuple[bytes, str, str]:
        file = identifier(str(metadata["id"]))
        mime = str(metadata.get("mimeType", ""))
        root = f"https://www.googleapis.com/drive/v3/files/{file}"
        if metadata.get("capabilities", {}).get("canDownload") is False:
            raise IntegrationFailure("The source owner disabled downloading this file")
        if mime == "application/vnd.google-apps.document":
            return (
                self.download(root + "/export", {"mimeType": "text/plain"}, maximum),
                ".txt",
                "text/plain",
            )
        extensions = {
            "application/pdf": ".pdf",
            "text/plain": ".txt",
            "text/markdown": ".md",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
        }
        if mime not in extensions:
            raise IntegrationFailure("Select a Google Doc, PDF, DOCX, TXT, or Markdown document")
        if int(metadata.get("size", 0)) > maximum:
            raise IntegrationFailure("Document exceeds the 10 MB import limit")
        return (
            self.download(root, {"alt": "media", "supportsAllDrives": "true"}, maximum),
            extensions[mime],
            mime,
        )


def jira_text(value: object, depth: int = 0) -> str:
    """Bounded plain-text rendering of Atlassian document nodes; never execute markup."""
    if depth > 20:
        return ""
    if isinstance(value, str):
        return value[:20000]
    if isinstance(value, dict):
        if isinstance(value.get("text"), str):
            return str(value["text"])[:20000]
        children = value.get("content", [])
        if isinstance(children, list):
            return "\n".join(jira_text(item, depth + 1) for item in children[:200])[:20000]
    return ""
