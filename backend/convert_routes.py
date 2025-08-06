#!/usr/bin/env python3
"""
Flask to FastAPI Route Conversion Script
This script helps convert Flask blueprint routes to FastAPI routers.
"""

import os
import re
import ast
from pathlib import Path

def convert_flask_to_fastapi(file_path):
    """Convert a Flask route file to FastAPI format"""
    
    with open(file_path, 'r') as f:
        content = f.read()
    
    # Basic replacements
    replacements = [
        # Imports
        (r'from flask import Blueprint, request, jsonify.*', 'from fastapi import APIRouter, Request, HTTPException, Depends\nfrom pydantic import BaseModel\nfrom typing import Optional, List, Dict, Any'),
        (r'from flask import.*', 'from fastapi import APIRouter, Request, HTTPException, Depends'),
        
        # Blueprint to Router
        (r'(\w+)_bp = Blueprint\([^)]+\)', r'router = APIRouter(prefix=\'/api\', tags=[\'\1\'])'),
        
        # Route decorators
        (r'@(\w+)_bp\.route\([\'"]([^\'"]*)[\'"]\s*,\s*methods=\[([^\]]*)\]\)', r'@router.\2(\'\1\')'),
        (r'@(\w+)_bp\.route\([\'"]([^\'"]*)[\'"]\)', r'@router.get(\'\1\')'),
        
        # Function definitions
        (r'def (\w+)\(([^)]*)\):', r'async def \1(\2request: Request, tenant: dict = Depends(require_tenant)):'),
        
        # Request handling
        (r'request\.get_json\(\)', r'request_data'),
        (r'request\.args\.get\(([^)]+)\)', r'Query(\1)'),
        (r'get_tenant_id\(\)', r'get_tenant_id(request)'),
        
        # Response handling
        (r'return jsonify\(([^)]+)\),?\s*(\d+)?', r'return \1'),
        (r'return jsonify\(([^)]+)\)', r'return \1'),
        
        # HTTP methods
        ('methods=[\'GET\']', 'get'),
        ('methods=[\'POST\']', 'post'),
        ('methods=[\'PUT\']', 'put'),
        ('methods=[\'DELETE\']', 'delete'),
        
        # Error handling
        (r'return jsonify\(\{[\'"]error[\'"]:\s*([^}]+)\}\),\s*(\d+)', r'raise HTTPException(status_code=\2, detail=\1)'),
    ]
    
    # Apply replacements
    for pattern, replacement in replacements:
        content = re.sub(pattern, replacement, content, flags=re.MULTILINE)
    
    return content

def create_template_conversion():
    """Create template files for manual conversion"""
    
    template = '''from fastapi import APIRouter, Request, HTTPException, Depends, Query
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
'''
    
    with open('/Users/zohaib/Desktop/Code/AI ATS/backend/route_conversion_template.py', 'w') as f:
        f.write(template)
    
    print("Template created: route_conversion_template.py")

def main():
    """Main conversion function"""
    
    routes_dir = Path('/Users/zohaib/Desktop/Code/AI ATS/backend/routes')
    
    # Files already converted
    converted_files = {
        'resume.py',
        'candidates.py', 
        'email_settings.py',
        'interview_slots.py'
    }
    
    # Files to convert
    files_to_convert = []
    for file_path in routes_dir.glob('*.py'):
        if file_path.name not in converted_files and file_path.name != '__init__.py':
            files_to_convert.append(file_path)
    
    print("Files that need conversion:")
    for file_path in files_to_convert:
        print(f"  - {file_path.name}")
    
    # Create template for manual conversion
    create_template_conversion()
    
    print("\n" + "="*50)
    print("CONVERSION INSTRUCTIONS")
    print("="*50)
    print("\nThe following files need to be converted manually using the template:")
    print("1. Use the template in 'route_conversion_template.py' as a reference")
    print("2. For each file, follow this pattern:")
    print("   - Replace Flask imports with FastAPI imports")
    print("   - Convert Blueprint to APIRouter")
    print("   - Convert route decorators (@bp.route) to FastAPI route decorators")
    print("   - Add async to function definitions")
    print("   - Add proper dependencies (require_tenant, require_role, etc.)")
    print("   - Convert request.get_json() to Pydantic models")
    print("   - Convert jsonify() returns to direct dict returns")
    print("   - Convert error returns to HTTPException raises")
    print("   - Update get_tenant_id() calls to include request parameter")
    
    print("\nKey conversion patterns:")
    print("- @bp.route('/path', methods=['GET']) -> @router.get('/path')")
    print("- def func(): -> async def func(request: Request, tenant: dict = Depends(require_tenant)):")
    print("- request.get_json() -> Create Pydantic model and use as parameter")
    print("- return jsonify({...}), 200 -> return {...}")
    print("- return jsonify({...}), 400 -> raise HTTPException(status_code=400, detail=...)")
    print("- get_tenant_id() -> get_tenant_id(request)")

if __name__ == "__main__":
    main() 