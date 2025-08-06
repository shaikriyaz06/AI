from functools import wraps
from fastapi import HTTPException, Depends
from fastapi.security import HTTPBearer
from starlette.requests import Request
from services.mongodb_service import mongodb
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_tenant_id_from_request(request: Request) -> str:
    """Get tenant ID from either X-Tenant-Id or X-Tenant-ID header"""
    tenant_id = request.headers.get('X-Tenant-Id') or request.headers.get('X-Tenant-ID')
    if not tenant_id:
        logger.error("No tenant ID provided in request")
        raise HTTPException(status_code=401, detail='Tenant ID required')
    return tenant_id

def get_tenant_from_request(request: Request):
    """Get tenant from database using tenant ID from headers"""
    tenant_id = get_tenant_id_from_request(request)
    tenant = mongodb.get_tenant(tenant_id)
    if not tenant:
        logger.error(f"Invalid tenant ID: {tenant_id}")
        raise HTTPException(status_code=401, detail='Invalid tenant')
    return tenant

# For backward compatibility with existing code
def get_tenant_id(request: Request) -> str:
    """Get tenant ID from request headers"""
    return get_tenant_id_from_request(request)

def require_tenant():
    """Dependency to require valid tenant"""
    def _require_tenant(request: Request):
        return get_tenant_from_request(request)
    return Depends(_require_tenant)

def require_feature(feature: str):
    """Dependency factory to require specific feature access"""
    def check_feature_access(request: Request):
        tenant_id = get_tenant_id_from_request(request)
        if not mongodb.check_feature_access(tenant_id, feature):
            logger.error(f"Feature {feature} not enabled for tenant {tenant_id}")
            raise HTTPException(status_code=403, detail=f'Feature {feature} not enabled for tenant')
        return True
    return Depends(check_feature_access) 