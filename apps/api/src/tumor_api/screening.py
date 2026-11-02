"""Screening routes expose summaries and campaign evidence, never source oracles."""

from pathlib import Path
from typing import Literal
from fastapi import APIRouter, HTTPException, Response
from tumor_dynamics.storage import Store
from tumor_dynamics.screening_data import ScreeningStore, ScreeningSummary
from tumor_dynamics.screening import CampaignRepository
from tumor_dynamics.screening_models import CampaignConfig, CampaignRecord
from tumor_dynamics.runs import RunId


def screening_router(root: Path | str | None) -> APIRouter:
    router = APIRouter(prefix="/screening")

    def repository():
        return CampaignRepository(Store(root))

    @router.get(
        "/snapshots",
        response_model=list[ScreeningSummary],
        operation_id="list_screening_snapshots",
    )
    def snapshots():
        return ScreeningStore(Store(root)).summaries()

    @router.get(
        "/campaigns", response_model=list[CampaignRecord], operation_id="list_campaigns"
    )
    def campaigns():
        return repository().list()

    @router.post(
        "/campaigns",
        response_model=CampaignRecord,
        status_code=201,
        operation_id="create_campaign",
    )
    def create(configuration: CampaignConfig):
        try:
            return repository().create(configuration)
        except KeyError as e:
            raise HTTPException(404, str(e)) from e
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @router.get(
        "/campaigns/{identity}",
        response_model=CampaignRecord,
        operation_id="get_campaign",
    )
    def detail(identity: RunId):
        try:
            return repository().get(identity)
        except KeyError as e:
            raise HTTPException(404, str(e)) from e

    @router.post(
        "/campaigns/{identity}/{action}",
        response_model=CampaignRecord,
        operation_id="campaign_action",
    )
    def action(
        identity: RunId, action: Literal["advance", "cancel", "retry", "finalize"]
    ):
        try:
            return getattr(repository(), action)(identity)
        except KeyError as e:
            raise HTTPException(404, str(e)) from e
        except ValueError as e:
            raise HTTPException(409, str(e)) from e

    @router.get(
        "/campaigns/{identity}/export",
        operation_id="export_campaign",
        response_class=Response,
        responses={
            200: {
                "content": {
                    "application/zip": {
                        "schema": {"type": "string", "format": "binary"}
                    }
                }
            }
        },
    )
    def export(identity: RunId):
        try:
            return Response(
                repository().export(identity),
                media_type="application/zip",
                headers={
                    "Content-Disposition": f'attachment; filename="campaign-{identity}.zip"'
                },
            )
        except KeyError as e:
            raise HTTPException(404, str(e)) from e

    return router
