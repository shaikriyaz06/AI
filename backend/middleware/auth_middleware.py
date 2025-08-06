from functools import wraps
from fastapi import HTTPException, Depends
from starlette.requests import Request
from services.mongodb_service import mongodb
from middleware.tenant_middleware import get_tenant_id_from_request
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_current_user_email(request: Request) -> str:
    """Get current user email from X-User-Email header"""
    user_email = request.headers.get('X-User-Email')
    if not user_email:
        logger.warning("No X-User-Email header provided in request")
        raise HTTPException(status_code=401, detail='User email required')
    return user_email

def get_current_user(request: Request):
    """Get the current user from the database"""
    try:
        tenant_id = get_tenant_id_from_request(request)
        user_email = get_current_user_email(request)
        
        logger.info(f"Getting current user: email={user_email}, tenant_id={tenant_id}")
        
        if not tenant_id:
            logger.error("No tenant ID available in get_current_user")
            raise HTTPException(status_code=401, detail='Tenant ID required')
        
        if not user_email:
            logger.error("No user email available in get_current_user")
            raise HTTPException(status_code=401, detail='User email required')
        
        user = mongodb.get_user(user_email, tenant_id)
        if not user:
            logger.error(f"User not found: email={user_email}, tenant_id={tenant_id}")
            raise HTTPException(status_code=401, detail='User not found')
        
        logger.info(f"Found user: {user.get('name')} ({user.get('email')}) with role {user.get('role')}")
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Exception in get_current_user: {str(e)}")
        raise HTTPException(status_code=500, detail='Authentication error')

def require_role(required_role: str):
    """Dependency factory to require a specific role for accessing an endpoint"""
    def check_role(request: Request):
        try:
            user = get_current_user(request)
            
            if user.get('role') != required_role:
                logger.error(f"User {user.get('email')} with role {user.get('role')} tried to access {required_role} endpoint")
                raise HTTPException(status_code=403, detail=f'Role {required_role} required')
            
            return user
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in role authentication: {str(e)}")
            raise HTTPException(status_code=500, detail='Authentication error')
    
    return Depends(check_role)

def require_roles(allowed_roles: list):
    """Dependency factory to require one of multiple roles for accessing an endpoint"""
    def check_roles(request: Request):
        try:
            user = get_current_user(request)
            
            user_role = user.get('role')
            if user_role not in allowed_roles:
                logger.error(f"User {user.get('email')} with role {user_role} tried to access endpoint requiring roles {allowed_roles}")
                raise HTTPException(status_code=403, detail=f'One of roles {allowed_roles} required')
            
            return user
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in role authentication: {str(e)}")
            raise HTTPException(status_code=500, detail='Authentication error')
    
    return Depends(check_roles) 