from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from bson import ObjectId
from datetime import datetime
from middleware.tenant_middleware import require_tenant, get_tenant_id
from services.mongodb_service import mongodb
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/api/email', tags=['email-templates'])

# Pydantic models
class EmailTemplateCreate(BaseModel):
    templateTag: str
    templateName: str
    subject: str
    body: str

class EmailTemplateUpdate(BaseModel):
    templateTag: Optional[str] = None
    templateName: Optional[str] = None
    subject: Optional[str] = None
    body: Optional[str] = None

@router.get('/templates')
async def get_templates(
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        templates = mongodb.get_email_templates(tenant_id)
        
        # Convert ObjectId to string for JSON serialization
        for template in templates:
            template['_id'] = str(template['_id'])
            
        return {
            'success': True,
            'templates': templates
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting email templates: {str(e)}")
        raise HTTPException(status_code=500, detail='Failed to get email templates')

@router.get('/templates/{template_id}')
async def get_template(
    template_id: str,
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        template = mongodb.get_email_template(ObjectId(template_id), tenant_id)
        
        if not template:
            raise HTTPException(status_code=404, detail='Template not found')
            
        template['_id'] = str(template['_id'])
        return template
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting email template: {str(e)}")
        raise HTTPException(status_code=500, detail='Failed to get email template')

@router.post('/templates')
async def create_template(
    template_data: EmailTemplateCreate,
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        data = template_data.dict()
        
        template = mongodb.create_email_template(tenant_id, data)
        template['_id'] = str(template['_id'])
        
        return template
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating email template: {str(e)}")
        raise HTTPException(status_code=500, detail='Failed to create email template')

@router.put('/templates/{template_id}')
async def update_template(
    template_id: str,
    template_data: EmailTemplateUpdate,
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Convert Pydantic model to dict and remove None values
        update_data = template_data.dict(exclude_unset=True)
        
        success = mongodb.update_email_template(ObjectId(template_id), tenant_id, update_data)
        
        if not success:
            raise HTTPException(status_code=404, detail='Template not found')
            
        template = mongodb.get_email_template(ObjectId(template_id), tenant_id)
        template['_id'] = str(template['_id'])
        
        return template
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating email template: {str(e)}")
        raise HTTPException(status_code=500, detail='Failed to update email template')

@router.delete('/templates/{template_id}')
async def delete_template(
    template_id: str,
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        success = mongodb.delete_email_template(ObjectId(template_id), tenant_id)
        
        if not success:
            raise HTTPException(status_code=404, detail='Template not found')
            
        return {'message': 'Template deleted successfully'}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting email template: {str(e)}")
        raise HTTPException(status_code=500, detail='Failed to delete email template') 