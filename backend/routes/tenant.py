from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from services.mongodb_service import mongodb
from middleware.tenant_middleware import require_tenant, get_tenant_id
from middleware.auth_middleware import get_current_user, get_current_user_email
from middleware.auth_middleware import require_role, require_roles
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(prefix='/api/tenant', tags=['tenant'])

# Pydantic models
class CreateTenantRequest(BaseModel):
    tenantId: str
    companyName: str
    adminEmail: str
    plan: str

class UpdateFeaturesRequest(BaseModel):
    features: Dict[str, bool]

class CreateUserRequest(BaseModel):
    name: str
    email: str
    role: str

class UpdateUserRequest(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None

@router.get('/me')
async def get_current_user_info(
    request: Request,
    tenant: dict = require_tenant()
):
    """Get current user information"""
    try:
        tenant_id = get_tenant_id(request)
        user_email = get_current_user_email(request)
        
        # Try to get user from database
        user = mongodb.get_user(user_email, tenant_id)
        
        if not user:
            # If user doesn't exist, create a default HR user for development
            logger.info(f"User {user_email} not found, creating default HR user")
            default_user = {
                'tenantId': tenant_id,
                'name': 'HR Admin',
                'email': user_email,
                'role': 'HR',
                'createdAt': datetime.utcnow()
            }
            result = mongodb.create_user(default_user)
            default_user['_id'] = str(result.inserted_id)
            user = default_user
        else:
            user['_id'] = str(user['_id'])
            
        return {
            'success': True,
            'user': user
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting current user: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post('/create')
async def create_tenant(request_data: CreateTenantRequest):
    try:
        # Set default features based on plan
        features = {
            'resumeAnalysis': True,  # Basic feature available to all
            'candidatePipeline': request_data.plan in ['premium', 'enterprise'],
            'chatbotFiltering': request_data.plan == 'enterprise'
        }
        
        tenant_data = {
            'tenantId': request_data.tenantId,
            'companyName': request_data.companyName,
            'adminEmail': request_data.adminEmail,
            'plan': request_data.plan,
            'features': features,
            'createdAt': datetime.utcnow()
        }
        
        result = mongodb.create_tenant(tenant_data)
        
        # Create admin user for the tenant
        admin_user = {
            'tenantId': request_data.tenantId,
            'email': request_data.adminEmail,
            'role': 'admin',
            'createdAt': datetime.utcnow(),
            'lastLogin': datetime.utcnow()
        }
        mongodb.create_user(admin_user)
        
        return {
            'success': True,
            'message': 'Tenant created successfully',
            'tenantId': request_data.tenantId
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating tenant: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/info')
async def get_tenant_info(
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Get tenant info from tenantsCollection
        tenant = mongodb.get_tenant(tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail='Tenant not found')
            
        # Get tenant features from tenantsConfigCollection
        features = mongodb.get_tenant_features(tenant_id)
        
        return {
            'success': True,
            'tenantId': tenant['tenantId'],
            'companyName': tenant['companyName'],
            'features': features
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting tenant info: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/features')
async def get_tenant_features(
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        features = mongodb.get_tenant_features(tenant_id)
        
        return {
            'success': True,
            'features': features
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting tenant features: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put('/features')
async def update_tenant_features(
    request_data: UpdateFeaturesRequest,
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        
        mongodb.update_tenant_features(tenant_id, request_data.features)
        
        return {
            'success': True,
            'message': 'Features updated successfully'
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating tenant features: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/users')
async def get_tenant_users(
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        users = mongodb.get_tenant_users(tenant_id)
        
        # Convert ObjectId to string
        for user in users:
            user['_id'] = str(user['_id'])
            
        return {
            'success': True,
            'users': users
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting tenant users: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/users/{user_id}')
async def get_user(
    user_id: str,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        user = mongodb.get_user_by_id(user_id, tenant_id)
        if not user:
            raise HTTPException(status_code=404, detail='User not found')
            
        user['_id'] = str(user['_id'])
        return {
            'success': True,
            'user': user
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post('/users')
async def create_user(
    request_data: CreateUserRequest,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Check if user already exists
        existing_user = mongodb.get_user(request_data.email, tenant_id)
        if existing_user:
            raise HTTPException(status_code=400, detail='User with this email already exists')
        
        user_data = {
            'tenantId': tenant_id,
            'name': request_data.name,
            'email': request_data.email,
            'role': request_data.role,
            'createdAt': datetime.utcnow()
        }
        
        result = mongodb.create_user(user_data)
        user_data['_id'] = str(result.inserted_id)
        
        return {
            'success': True,
            'message': 'User created successfully',
            'user': user_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating user: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put('/users/{user_id}')
async def update_user(
    user_id: str,
    request_data: UpdateUserRequest,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Check if user exists
        existing_user = mongodb.get_user_by_id(user_id, tenant_id)
        if not existing_user:
            raise HTTPException(status_code=404, detail='User not found')
        
        # Prepare update data
        update_data = request_data.dict(exclude_unset=True)
        if update_data:
            update_data['updatedAt'] = datetime.utcnow()
            mongodb.update_user(user_id, update_data)
        
        return {
            'success': True,
            'message': 'User updated successfully'
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete('/users/{user_id}')
async def delete_user(
    user_id: str,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Check if user exists
        existing_user = mongodb.get_user_by_id(user_id, tenant_id)
        if not existing_user:
            raise HTTPException(status_code=404, detail='User not found')
        
        mongodb.delete_user(user_id)
        
        return {
            'success': True,
            'message': 'User deleted successfully'
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting user: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/users/role/{role}')
async def get_users_by_role(
    role: str,
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        users = mongodb.get_users_by_role(tenant_id, role)
        
        # Convert ObjectId to string
        for user in users:
            user['_id'] = str(user['_id'])
            
        return {
            'success': True,
            'users': users
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting users by role: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e)) 