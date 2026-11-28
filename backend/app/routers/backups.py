from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import BackupLog, User
from ..security import require_owner
from ..services.backups import create_business_backup, read_backup_bytes

router = APIRouter(prefix="/api/backups", tags=["Daily Encrypted Backups"])


@router.get("")
def list_backups(
    owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(BackupLog)
        .filter(BackupLog.business_id == owner.business_id)
        .order_by(BackupLog.created_at.desc())
        .limit(30)
        .all()
    )
    return [
        {
            "id": l.id,
            "filename": l.filename,
            "file_size_bytes": l.file_size_bytes,
            "encrypted": l.encrypted,
            "backup_type": l.backup_type,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@router.post("/run")
def trigger_manual_backup(
    owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    log = create_business_backup(db, owner.business_id, backup_type="manual")
    return {
        "id": log.id,
        "filename": log.filename,
        "file_size_bytes": log.file_size_bytes,
        "encrypted": log.encrypted,
        "backup_type": log.backup_type,
        "created_at": log.created_at.isoformat(),
    }


@router.get("/{backup_id}/download")
def download_backup(
    backup_id: int,
    decrypt_json: bool = Query(default=False),
    owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    log = (
        db.query(BackupLog)
        .filter(BackupLog.id == backup_id, BackupLog.business_id == owner.business_id)
        .first()
    )
    if not log:
        raise HTTPException(status_code=404, detail="Backup record not found.")

    try:
        data = read_backup_bytes(log.filename, decrypt=decrypt_json)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Backup file no longer exists on disk.")

    if decrypt_json:
        return Response(
            content=data,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{log.filename}.json"'},
        )
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{log.filename}"'},
    )
