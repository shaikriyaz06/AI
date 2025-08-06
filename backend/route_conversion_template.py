from fastapi import APIRouter, Request, HTTPException, Depends, Query
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from middleware.tenant_middleware import require_tenant, get_tenant_id, require_feature
from middleware.auth_middleware import require_role, require_roles
from services.mongodb_service import mongodb
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/api/{route_prefix}', tags=['{route_name}'])

# Pydantic models for request bodies
class ExampleRequest(BaseModel):
    field1: str
    field2: Optional[str] = None

class ExampleResponse(BaseModel):
    success: bool
    data: Optional[Dict] = None

# Example route conversion pattern:
@router.get('/{endpoint}')
async def example_endpoint(
    request: Request,
    tenant: dict = Depends(require_tenant),
    # Add other dependencies as needed:
    # user: dict = Depends(require_role('HR')),
    # feature_check: bool = Depends(require_feature('feature_name'))
):
    try:
        tenant_id = get_tenant_id(request)
        # Your logic here
        
        return {"success": True, "data": "example"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in example_endpoint: {{str(e)}}")
        raise HTTPException(status_code=500, detail=str(e))

# POST example with request body:
@router.post('/{endpoint}')
async def example_post_endpoint(
    request_data: ExampleRequest,
    request: Request,
    tenant: dict = Depends(require_tenant)
):
    try:
        tenant_id = get_tenant_id(request)
        # Access request data: request_data.field1, request_data.field2
        
        return {"success": True}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in example_post_endpoint: {{str(e)}}")
        raise HTTPException(status_code=500, detail=str(e))

# Path parameter example:
@router.get('/{endpoint}/{{item_id}}')
async def example_path_param_endpoint(
    item_id: str,
    request: Request,
    tenant: dict = Depends(require_tenant)
):
    try:
        tenant_id = get_tenant_id(request)
        # Use item_id parameter
        
        return {"success": True, "item_id": item_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in example_path_param_endpoint: {{str(e)}}")
        raise HTTPException(status_code=500, detail=str(e))

# Query parameter example:
@router.get('/{endpoint}/search')
async def example_query_param_endpoint(
    request: Request,
    query: Optional[str] = Query(None),
    limit: Optional[int] = Query(10),
    tenant: dict = Depends(require_tenant)
):
    try:
        tenant_id = get_tenant_id(request)
        # Use query parameters
        
        return {"success": True, "query": query, "limit": limit}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in example_query_param_endpoint: {{str(e)}}")
        raise HTTPException(status_code=500, detail=str(e))
