"""Explicit local-only runner for durable CSV and mock execution events."""

import time

from app.core.config import Settings, get_settings
from app.db.sync import create_sync_session_factory
from app.workers.audience_import_worker import AudienceImportWorker
from app.workers.mock_campaign_worker import MockCampaignWorker
from app.workers.outbox_service import publish_pending_outbox_events


def process_once(settings: Settings) -> int:
    if settings.app_env != "local" or settings.deployment_environment != "development":
        raise RuntimeError(
            "Local outbox processing requires local development settings"
        )
    engine, factory = create_sync_session_factory(settings.get_database_url())
    try:
        imports = AudienceImportWorker(factory, settings.audience_import_storage_dir)
        executions = MockCampaignWorker(factory, batch_size=500)
        return publish_pending_outbox_events(
            factory,
            lambda job, org, event: imports.process(job, org),
            publish_execution_task=lambda job, org, event: executions.process(job, org),
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    while True:
        if not process_once(get_settings()):
            time.sleep(2)
