"""Local development document upload."""

import ntpath
import re
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, UploadFile, status

from app.api.dependencies import development_user
from app.api.schemas import DocumentUploadResponse
from app.core.exceptions import ConfigurationError, EmbeddingError, IngestionError
from app.core.permissions import UserContext
from app.db.connection import connect_database
from app.db.repository import persist_document
from app.embeddings.service import EmbeddingService
from app.ingestion.loaders import MAX_FILE_SIZE, SUPPORTED_FILE_TYPES
from app.ingestion.pipeline import ingest_document

router = APIRouter()


@router.post(
    "/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    file: UploadFile, user: Annotated[UserContext, Depends(development_user)]
) -> DocumentUploadResponse:
    """Ingest and persist one document for the fixed local development user."""
    try:
        filename = file.filename
        disposition = file.headers.get("content-disposition", "")
        original = re.search(
            r'(?:^|;)\s*filename\s*=\s*(?:"([^"]*)"|([^;\s]*))',
            disposition,
            re.IGNORECASE,
        )
        raw_filename = (original.group(1) or original.group(2)) if original else None
        if (
            not filename
            or not raw_filename
            or any(character in raw_filename for character in ("/", "\\", ":"))
            or len(filename) > 255
            or filename != filename.strip()
            or "/" in filename
            or "\\" in filename
            or (
                ntpath.isreserved(filename)
                if hasattr(ntpath, "isreserved")
                else PureWindowsPath(filename).is_reserved()
            )
            or any(ord(character) < 32 for character in filename)
        ):
            raise HTTPException(status_code=400, detail="Invalid filename")
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_FILE_TYPES:
            raise HTTPException(status_code=415, detail="Unsupported file type")

        with TemporaryDirectory(prefix="securerag-upload-") as directory:
            path = Path(directory) / ("document" + suffix)
            with path.open("wb") as destination:
                total = 0
                while block := file.file.read(64 * 1024):
                    total += len(block)
                    if total > MAX_FILE_SIZE:
                        raise HTTPException(
                            status_code=413, detail="File exceeds size limit"
                        )
                    destination.write(block)
            result = ingest_document(path, user, chunk_size=1000)
            result.document.filename = filename
            with EmbeddingService() as service:
                vectors = service.embed_documents(
                    [chunk.text for chunk in result.chunks]
                )
            with connect_database() as connection:
                persist_document(connection, result, vectors)
            return DocumentUploadResponse(
                document_id=result.document.id,
                filename=filename,
                chunk_count=len(result.chunks),
            )
    except IngestionError:
        raise HTTPException(status_code=400, detail="Invalid document") from None
    except (EmbeddingError, ConfigurationError):
        raise HTTPException(
            status_code=503, detail="Required service unavailable"
        ) from None
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    except OSError:
        raise HTTPException(
            status_code=500, detail="Unable to process upload"
        ) from None
    finally:
        file.file.close()
