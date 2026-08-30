"""Single background directory job management."""

import threading
import uuid
import logging

from backend.application.directory_processing_service import DirectoryProcessingService
from backend.application.image_processing_service import ProcessingCoordinator
from backend.domain.processing_error import ProcessingError, ProcessingInProgressError
from backend.domain.processing_settings import ProcessingSettings

LOGGER = logging.getLogger(__name__)


class ProcessingJobService:
    """Run at most one directory job and expose thread-safe snapshots."""

    def __init__(self, directory_service: DirectoryProcessingService, coordinator: ProcessingCoordinator):
        self.directory_service, self.coordinator = directory_service, coordinator
        self.jobs: dict[str, dict] = {}
        self.state_lock = threading.Lock()

    def start(self, input_id: str, settings_value: dict) -> dict:
        """Acquire the global slot and start one daemon directory worker."""

        settings = ProcessingSettings.from_dict(settings_value)
        if not self.coordinator.lock.acquire(False):
            raise ProcessingInProgressError()
        try:
            job_id = str(uuid.uuid4())
            inspection = self.directory_service.inspect(input_id, discard_single_result=False)
            if inspection["targetFileCount"] == 0:
                raise ProcessingError("NO_TARGET_IMAGES", "対象画像がありません。")
            state = {"jobId": job_id, "status": "running", "totalFiles": inspection["targetFileCount"],
                     "processedFiles": 0, "currentFilename": "", "censoredFiles": 0,
                     "undetectedFiles": 0, "failedFiles": 0}
            with self.state_lock:
                self.jobs[job_id] = state
            threading.Thread(target=self._run, args=(job_id, input_id, settings), daemon=True,
                             name=f"DirectoryJob-{job_id[:8]}").start()
            LOGGER.info("Directory job started: jobId=%s inputId=%s totalFiles=%d",
                        job_id, input_id, inspection["targetFileCount"])
        except Exception:
            self.coordinator.lock.release()
            raise
        return {"jobId": job_id, "status": "started"}

    def get(self, job_id: str) -> dict:
        """Return a copy of one job state."""

        with self.state_lock:
            if job_id not in self.jobs: raise ProcessingError("INVALID_INPUT_REFERENCE", "ジョブが見つかりません。")
            return dict(self.jobs[job_id])

    def _run(self, job_id, input_id, settings):
        def update(processed, current, censored, undetected, failed):
            with self.state_lock:
                self.jobs[job_id].update(processedFiles=processed, currentFilename=current,
                                         censoredFiles=censored, undetectedFiles=undetected, failedFiles=failed)
        try:
            result = self.directory_service.process(input_id, settings, update)
            with self.state_lock: self.jobs[job_id] = {"jobId": job_id, **result}
            LOGGER.info("Directory job completed: jobId=%s", job_id)
        except Exception as error:
            LOGGER.exception("Directory job failed: jobId=%s", job_id)
            with self.state_lock:
                self.jobs[job_id].update(status="error", error={"code": getattr(error, "code", "IMAGE_PROCESSING_FAILED"),
                                                                 "message": str(error)})
        finally:
            self.coordinator.lock.release()
