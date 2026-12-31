import uuid
from fastapi import APIRouter, Depends, File, Form, UploadFile
from app.core.config import get_settings
from app.core.dependencies import Context, require
from app.schemas.asset import AssetOut, Envelope
from app.services import asset_service

router = APIRouter(prefix="/assets", tags=["assets"])


def read_limited(file: UploadFile) -> bytes:
    return file.file.read(get_settings().max_upload_mb * 1_000_000 + 1)


@router.post("/upload", status_code=201, response_model=Envelope[AssetOut])
def upload(file: UploadFile = File(...), parent_asset_id: uuid.UUID | None = Form(None),
           ctx: Context = Depends(require("analyst", "publisher"))):
    asset = asset_service.ingest(ctx, file.filename or "file", file.content_type, read_limited(file), parent_asset_id)
    return {"data": asset}
