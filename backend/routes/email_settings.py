from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel, validator
from middleware.tenant_middleware import require_tenant, get_tenant_id
from services.mongodb_service import mongodb
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/api/email', tags=['email-settings'])

class EmailSettingsUpdate(BaseModel):
    mode: str
    templateTag: str
    scheduleIntervalInDays: int
    scoreThreshold: float
    
    @validator('scheduleIntervalInDays')
    def validate_interval(cls, v):
        if v < 0:
            raise ValueError('scheduleIntervalInDays must be a positive integer')
        return v
    
    @validator('scoreThreshold')
    def validate_threshold(cls, v):
        if not 0 <= v <= 100:
            raise ValueError('scoreThreshold must be a number between 0 and 100')
        return v

@router.get('/settings')
async def get_settings(
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        settings = mongodb.get_email_settings(tenant_id)
        return settings
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting email settings: {str(e)}")
        raise HTTPException(status_code=500, detail='Failed to get email settings')

@router.put('/settings')
async def update_settings(
    settings_data: EmailSettingsUpdate,
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Convert Pydantic model to dict
        data = settings_data.dict()
        
        mongodb.update_email_settings(tenant_id, data)
        return data
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating email settings: {str(e)}")
        raise HTTPException(status_code=500, detail='Failed to update email settings') 