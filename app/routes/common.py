from contextlib import contextmanager
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import quote

from fastapi import Request

from app import config, output_files
from app.sessions import Sessions


def sessions(request: Request) -> Sessions:
    return request.app.state.sessions


def media(path):
    file = Path(path)
    relative = file.relative_to(config.OUTPUTS_DIR).as_posix()
    return f"/api/output/{quote(relative)}?v={file.stat().st_mtime_ns}"


def generation_error(error):
    if isinstance(error, MemoryError) or re.search(
            r"out of memory|cublas_status_alloc_failed|\boom\b", str(error), re.I):
        return "err.gen_oom"
    return "err.gen_failed"


@contextmanager
def upload_path(upload, suffix):
    with TemporaryDirectory() as folder:
        path = Path(folder) / (output_files.safe_stem(output_files.source_stem(upload.filename or "")) + suffix)
        with path.open("wb") as dest:
            shutil.copyfileobj(upload.file, dest)
        yield str(path)
