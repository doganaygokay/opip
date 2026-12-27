"""Starting an import of a cluster's folder, from the API or the command line."""

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, InvalidInputError
from app.models import Job, JobType, SourceType
from app.services.clusters import get_cluster
from app.workers import queue


def start_import(session: Session, cluster_id: str, *, retry_rejected: bool = False) -> Job:
    """Queue an import of the cluster and commit. One import per cluster at a time."""
    cluster = get_cluster(session, cluster_id)
    if SourceType(cluster.source_type).is_synthetic:
        raise InvalidInputError("Synthetic datasets are imported when they are generated")
    if not cluster.enabled:
        raise ConflictError("The cluster is disabled")
    try:
        job = queue.enqueue(
            session,
            JobType.IMPORT,
            {
                "cluster_pk": cluster.id,
                "retry_rejected": retry_rejected,
                "subject": cluster.cluster_id,
            },
            dedupe_key=f"import:{cluster.id}",
        )
    except queue.JobAlreadyActiveError as error:
        raise ConflictError("An import of this cluster is already queued or running") from error
    session.commit()
    session.refresh(job)
    return job
