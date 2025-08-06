from fastapi import APIRouter, Request, HTTPException, Depends, Query
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from bson import ObjectId
from datetime import datetime
from middleware.tenant_middleware import require_tenant, get_tenant_id
from middleware.auth_middleware import require_role
from services.mongodb_service import mongodb

router = APIRouter(prefix='/api', tags=['interview-slots'])

class InterviewSlotCreate(BaseModel):
    job_id: str
    interviewer_id: str
    start_time: datetime
    end_time: datetime
    status: Optional[str] = "available"
    notes: Optional[str] = ""

class InterviewSlotUpdate(BaseModel):
    interviewer_id: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    status: Optional[str] = None
    notes: Optional[str] = None

@router.post('/interview-slots')
async def create_interview_slot(
    slot_data: InterviewSlotCreate,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    """Create a new interview slot"""
    try:
        tenant_id = get_tenant_id(request)
        data = slot_data.dict()
        created_slot = mongodb.create_interview_slot(data, tenant_id)
        return created_slot
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get('/interview-slots')
async def get_interview_slots(
    request: Request,
    job_id: Optional[str] = Query(None),
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    """Get all interview slots, optionally filtered by job_id"""
    try:
        tenant_id = get_tenant_id(request)
        print(f"Fetching slots for job_id: {job_id}, tenant_id: {tenant_id}")  # Debug log
        slots = mongodb.get_interview_slots(tenant_id, job_id)
        print(f"Found slots: {slots}")  # Debug log
        return slots or []
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error fetching slots: {str(e)}")  # Debug log
        raise HTTPException(status_code=400, detail=str(e))

@router.get('/interview-slots/job/{job_id}')
async def get_slots_by_job(
    job_id: str,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    """Get all interview slots for a specific job"""
    try:
        tenant_id = get_tenant_id(request)
        slots = mongodb.get_interview_slots(tenant_id, job_id)
        return slots or []
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get('/interview-slots/{slot_id}')
async def get_interview_slot(
    slot_id: str,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    """Get a specific interview slot by ID"""
    try:
        tenant_id = get_tenant_id(request)
        slot = mongodb.get_interview_slot_by_id(slot_id, tenant_id)
        return slot or {}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.put('/interview-slots/{slot_id}')
async def update_interview_slot(
    slot_id: str,
    slot_data: InterviewSlotUpdate,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    """Update an existing interview slot"""
    try:
        tenant_id = get_tenant_id(request)
        data = slot_data.dict(exclude_unset=True)  # Only include fields that were set
        updated_slot = mongodb.update_interview_slot(slot_id, data, tenant_id)
        
        if not updated_slot:
            raise HTTPException(status_code=404, detail="Interview slot not found")
        
        return updated_slot
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.delete('/interview-slots/{slot_id}')
async def delete_interview_slot(
    slot_id: str,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    """Delete an interview slot"""
    try:
        tenant_id = get_tenant_id(request)
        success = mongodb.delete_interview_slot(slot_id, tenant_id)
        if not success:
            raise HTTPException(status_code=404, detail="Interview slot not found")
        return {"message": "Interview slot deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) 