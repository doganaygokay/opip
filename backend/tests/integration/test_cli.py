"""The import command: the same rules as the API, usable with oc exec."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import cli
from app.core.config import Settings
from app.models import Job, JobType
from app.workers.main import Worker
from tests.factories import record, write_batch
from tests.integration.test_api import CLUSTER

pytestmark = pytest.mark.integration


def test_import_command_queues_once_and_reports_the_result(
    client: TestClient,
    settings: Settings,
    session: Session,
    worker: Worker,
    capsys: pytest.CaptureFixture[str],
) -> None:
    folder = settings.import_dir / "real-01"
    write_batch(folder, "b1", [record(0), record(1)])
    body = CLUSTER | {
        "cluster_id": "real-01",
        "source_type": "shared_folder",
        "folder_path": str(folder),
    }
    assert client.post("/api/v1/clusters", json=body).status_code == 201

    assert cli.main(["import", "real-01"]) == 0
    assert "Import of real-01, job" in capsys.readouterr().out
    # One import per cluster at a time, as from the page.
    assert cli.main(["import", "real-01"]) == 2
    assert "already queued or running" in capsys.readouterr().err
    assert cli.main(["import", "missing"]) == 2
    assert "does not exist" in capsys.readouterr().err

    job = session.query(Job).filter_by(type=JobType.IMPORT).one()
    assert job.params["retry_rejected"] is False
    worker.run_next()
    assert cli._follow(session, job, interval=0) == 0
    assert capsys.readouterr().out.strip() not in ("", "None")
