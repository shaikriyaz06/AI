from fastapi import APIRouter, Request, HTTPException, Depends
from middleware.tenant_middleware import get_tenant_id, require_tenant
from services.mongodb_service import mongodb
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/api', tags=['candidates'])

@router.get('/candidates')
async def get_all_candidates(
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        candidates = mongodb.get_all_candidates(tenant_id)
        # Convert ObjectId to string
        for c in candidates:
            c['_id'] = str(c['_id'])
        return {'success': True, 'candidates': candidates}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching candidates: {str(e)}")
        raise HTTPException(status_code=500, detail='Failed to fetch candidates') 