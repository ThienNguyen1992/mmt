"""Router tiếp nhận lô sự kiện hoạt động (telemetry) từ thiết bị Agent (/events)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import get_current_device
from app.database import get_db
from app.models.app_name import AppDisplayName
from app.models.child_request import ChildRequest
from app.models.device import Device
from app.models.event import Event, EventType
from app.schemas.event import (
    MAX_APP_NAMES_PER_DEVICE,
    AppNamesRequest,
    AppNamesResponse,
    EventBatchRequest,
    EventBatchResponse,
)
from app.shared_utils.request_limits import max_extra_time_requests_for_time

router = APIRouter(prefix="/events", tags=["events"])


# Agent
# Tiếp nhận lô sự kiện từ thiết bị Agent:
# 1. Kiểm tra toàn bộ item có device_id và child_id khớp với thiết bị hiện tại (lệch trả 403).
# 2. Với từng sự kiện, kiểm tra idempotency_key để bỏ qua bản ghi trùng và chèn Event trong savepoint; nếu gặp IntegrityError thì tính là trùng.
# 3. Nếu là sự kiện unlock_request có subject, phân loại wrong_block hoặc extra_time (kiểm tra giới hạn số lần xin thêm giờ trong ngày) rồi tạo ChildRequest.
# 4. Commit giao dịch và trả về số lượng sự kiện đã chèn và bị bỏ qua.
@router.post("/batch", response_model=EventBatchResponse)
def ingest_event_batch(
    payload: EventBatchRequest,
    db: Session = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    """Lưu hàng loạt sự kiện từ Agent có chống trùng idempotency và tự tạo ChildRequest.

    Ví dụ Input:
        payload=EventBatchRequest(events=[EventItem(idempotency_key="k1", ...)])
    Ví dụ Output:
        EventBatchResponse(inserted=1, skipped_duplicates=0)
    """
    for item in payload.events:
        if item.device_id != device.id or item.child_id != device.child_id:
            raise HTTPException(
                status_code=403, detail="device_id/child_id không khớp token thiết bị"
            )

    inserted = 0
    skipped = 0

    batch_keys = [item.idempotency_key for item in payload.events]
    existing_keys: set[str] = (
        {
            row[0]
            for row in db.query(Event.idempotency_key)
            .filter(Event.idempotency_key.in_(batch_keys))
            .all()
        }
        if batch_keys
        else set()
    )
    used_extra_by_date: dict[str, int] = {}

    for item in payload.events:
        if item.idempotency_key in existing_keys:
            skipped += 1
            continue

        ev = Event(
            idempotency_key=item.idempotency_key,
            ts=item.ts,
            device_id=device.id,
            child_id=device.child_id,
            type=item.type,
            subject=item.subject,
            duration_sec=item.duration_sec,
            policy_id=item.policy_id,
        )
        try:
            with db.begin_nested():
                db.add(ev)
                db.flush()
            existing_keys.add(item.idempotency_key)
            inserted += 1

            # Tự tạo ChildRequest nếu event là unlock_request (NT3)
            if item.type == EventType.unlock_request and item.subject:
                req_type = (
                    "wrong_block" if item.subject.startswith("wrong_block:") else "extra_time"
                )
                subj = item.subject.removeprefix("wrong_block:")
                ev_dt = item.ts or datetime.now(timezone.utc)
                local_dt = (
                    ev_dt.astimezone()
                    if ev_dt.tzinfo
                    else ev_dt.replace(tzinfo=timezone.utc).astimezone()
                )
                req_date = local_dt.strftime("%Y-%m-%d")
                allow_insert = True
                if req_type == "extra_time":
                    max_allowed = max_extra_time_requests_for_time(local_dt)
                    if req_date not in used_extra_by_date:
                        used_extra_by_date[req_date] = (
                            db.query(ChildRequest.id)
                            .filter(
                                ChildRequest.child_id == device.child_id,
                                ChildRequest.request_type == "extra_time",
                                ChildRequest.requested_date == req_date,
                            )
                            .count()
                        )
                    allow_insert = used_extra_by_date[req_date] < max_allowed
                    if allow_insert:
                        used_extra_by_date[req_date] += 1
                if allow_insert:
                    db.add(
                        ChildRequest(
                            child_id=device.child_id,
                            device_id=device.id,
                            request_type=req_type,
                            subject=subj,
                            requested_minutes=15 if req_type == "extra_time" else None,
                            requested_date=req_date,
                        )
                    )
        except IntegrityError:
            existing_keys.add(item.idempotency_key)
            skipped += 1

    db.commit()
    return EventBatchResponse(inserted=inserted, skipped_duplicates=skipped)


# Agent
# Cập nhật hoặc thêm mới danh bạ tên hiển thị ứng dụng cho thiết bị:
# 1. Truy vấn các bản ghi AppDisplayName hiện có của thiết bị thành map theo process_name.
# 2. Duyệt từng item: nếu đã có và display_name thay đổi thì cập nhật; nếu chưa có và chưa vượt MAX_APP_NAMES_PER_DEVICE thì thêm mới, ngược lại bỏ qua.
# 3. Commit thay đổi và trả về số lượng bản ghi đã thêm mới, cập nhật và bỏ qua.
@router.post("/app-names", response_model=AppNamesResponse)
def upsert_app_names(
    payload: AppNamesRequest,
    db: Session = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    """Lưu danh bạ tên hiển thị ứng dụng mà Agent đọc từ file .exe trên máy của trẻ.

    Chỉ chứa metadata phần mềm (tên tiến trình, tên sản phẩm), không phải dữ liệu hoạt động.

    Ví dụ Input:
        payload=AppNamesRequest(names=[AppNameItem(process_name="r5apex.exe",
        display_name="Apex Legends")])
    Ví dụ Output:
        AppNamesResponse(saved=1, updated=0, skipped=0)
    """
    existing = {
        row.process_name: row
        for row in db.query(AppDisplayName).filter(AppDisplayName.device_id == device.id).all()
    }
    saved = updated = skipped = 0
    for item in payload.names:
        row = existing.get(item.process_name)
        if row is not None:
            if row.display_name != item.display_name:
                row.display_name = item.display_name
                updated += 1
            continue
        if len(existing) >= MAX_APP_NAMES_PER_DEVICE:
            skipped += 1
            continue
        row = AppDisplayName(
            device_id=device.id,
            child_id=device.child_id,
            process_name=item.process_name,
            display_name=item.display_name,
        )
        db.add(row)
        existing[item.process_name] = row
        saved += 1
    db.commit()
    return AppNamesResponse(saved=saved, updated=updated, skipped=skipped)
