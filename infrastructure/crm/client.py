from __future__ import annotations

import asyncio
import json
from typing import Any
from urllib.request import Request, urlopen

from core.settings import settings
from schemas.crm import CRMOrganizationDTO, CRMOrganizationListItemDTO


class CRMClient:
    def __init__(self, base_url: str | None = None, timeout_seconds: float | None = None):
        self.base_url = (base_url or settings.CRM_BASE_URL).rstrip("/")
        self.timeout_seconds = timeout_seconds or settings.CRM_TIMEOUT_SECONDS

    def _fetch_organization_sync(self, organization_id: str) -> CRMOrganizationDTO:
        url = f"{self.base_url}/api/organizations/{organization_id}"
        request = Request(url, headers={"Accept": "application/json"})

        with urlopen(request, timeout=self.timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))

        return CRMOrganizationDTO.model_validate(payload)

    def _fetch_organizations_sync(self) -> list[CRMOrganizationListItemDTO]:
        url = f"{self.base_url}/api/organizations/all"
        request = Request(url, headers={"Accept": "application/json"})

        with urlopen(request, timeout=self.timeout_seconds) as response:
            payload: Any = json.loads(response.read().decode("utf-8"))

        return [CRMOrganizationListItemDTO.model_validate(item) for item in payload]

    async def get_organization(self, organization_id: str) -> CRMOrganizationDTO:
        return await asyncio.to_thread(self._fetch_organization_sync, organization_id)

    async def get_all_organizations(self) -> list[CRMOrganizationListItemDTO]:
        return await asyncio.to_thread(self._fetch_organizations_sync)
