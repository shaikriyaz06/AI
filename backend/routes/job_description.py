from fastapi import APIRouter, Request, HTTPException, Depends, Query, Body
from pydantic import BaseModel
from typing import List, Optional, Annotated
from pydantic import BaseModel, Field
from qdrant_client import QdrantClient
from typing import Optional, List, Dict, Any
from bson import ObjectId
from datetime import datetime
from middleware.tenant_middleware import require_tenant, get_tenant_id
from middleware.auth_middleware import require_role, require_roles, get_current_user
from services.mongodb_service import mongodb
from dependencies.db import get_vector_db
from utils.job_description import JobDescription
from utils.answer import Answer
from schemas.schemas import Conversation
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(prefix='/api/jobs', tags=['job-descriptions'])

# Pydantic models
class JobCreate(BaseModel):
    title: str
    department: Optional[str] = None
    experienceLevel: Optional[str] = None
    employmentType: Optional[str] = None
    description: Optional[str] = None
    requirements: Optional[List[str]] = None
    skills: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    status: Optional[str] = "draft"

class JobUpdate(BaseModel):
    title: Optional[str] = None
    department: Optional[str] = None
    experienceLevel: Optional[str] = None
    employmentType: Optional[str] = None
    description: Optional[str] = None
    requirements: Optional[List[str]] = None
    skills: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    status: Optional[str] = None

class JobAssignment(BaseModel):
    userId: str

@router.get('')
async def get_jobs(
    request: Request,
    status: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    experienceLevel: Optional[str] = Query(None),
    employmentType: Optional[str] = Query(None),
    tenant: dict = require_tenant(),
    current_user: dict = Depends(get_current_user)
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Get query parameters
        filters = {
            'status': status,
            'department': department,
            'experienceLevel': experienceLevel,
            'employmentType': employmentType
        }
        
        # Filter jobs based on user role
        if current_user['role'] == 'HR':
            # HR can see all jobs
            jobs = mongodb.get_jobs(tenant_id, filters)
        elif current_user['role'] == 'HIRING_MANAGER':
            # Hiring managers can only see their assigned jobs
            user_id = str(current_user['_id'])  # Ensure user_id is a string
            logger.info(f"HIRING_MANAGER {user_id} requesting jobs for tenant {tenant_id}")
            jobs = mongodb.get_assigned_jobs_for_user(tenant_id, user_id, filters)
            logger.info(f"Found {len(jobs)} jobs for hiring manager {user_id}")
        else:
            # Other roles have no access
            raise HTTPException(status_code=403, detail='Access denied')
        
        # Convert ObjectId to string
        for job in jobs:
            job['_id'] = str(job['_id'])
            
        return {
            'success': True,
            'jobs': jobs
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting jobs: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/assignments')
async def get_all_assignments(
    request: Request,
    tenant: dict = require_tenant(),
    current_user: dict = Depends(get_current_user)
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Check if user is authenticated
        if not current_user:
            logger.error("No authenticated user found in get_all_assignments")
            raise HTTPException(status_code=401, detail='Authentication required')
        
        user_role = current_user.get('role')
        if user_role == 'HR':
            # HR can see all assignments
            assignments = mongodb.get_all_job_assignments(tenant_id)
        elif user_role == 'HIRING_MANAGER':
            # Hiring managers can only see assignments for their jobs
            user_id = str(current_user['_id'])
            user_assignments = mongodb.get_user_job_assignments(tenant_id, user_id)
            assignments = user_assignments  # This returns assignments in the expected format
        else:
            logger.error(f"User {current_user.get('email')} with role {user_role} tried to access assignments endpoint")
            raise HTTPException(status_code=403, detail='Access denied')
        
        return {
            'success': True,
            'assignments': assignments
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting all assignments: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/search')
async def search_jobs(
    request: Request,
    query: Optional[str] = Query(''),
    tags: Optional[List[str]] = Query(None),
    skills: Optional[List[str]] = Query(None),
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Search jobs
        jobs = mongodb.search_jobs(tenant_id, query, tags or [], skills or [])
        
        # Convert ObjectId to string
        for job in jobs:
            job['_id'] = str(job['_id'])
            
        return {
            'success': True,
            'jobs': jobs
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error searching jobs: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/{job_id}')
async def get_job(
    job_id: str,
    request: Request,
    tenant: dict = require_tenant(),
    current_user: dict = Depends(get_current_user)
):
    try:
        tenant_id = get_tenant_id(request)
        
        job = mongodb.get_job(job_id, tenant_id)
        
        if not job:
            raise HTTPException(status_code=404, detail='Job not found')
        
        # Check access based on user role
        if current_user['role'] == 'HR':
            # HR can access any job
            pass
        elif current_user['role'] == 'HIRING_MANAGER':
            # Check if this job is assigned to the hiring manager
            user_id = str(current_user['_id'])  # Ensure user_id is a string
            assignment = mongodb.get_job_assignment(tenant_id, job_id)
            if not assignment or assignment['userId'] != user_id:
                logger.info(f"Access denied for user {user_id} to job {job_id}. Assignment: {assignment}")
                raise HTTPException(status_code=403, detail='Access denied - job not assigned to you')
        else:
            raise HTTPException(status_code=403, detail='Access denied')
            
        job['_id'] = str(job['_id'])
        return {
            'success': True,
            'job': job
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting job: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post('')
async def create_job(
    vector_db: Annotated[QdrantClient, Depends(get_vector_db)],
    job_data: JobCreate,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        data = job_data.dict()
        
        # Add tenant ID
        data['tenantId'] = tenant_id
        
        # Create job
        result = mongodb.create_job(data)
        created_job = mongodb.get_job(str(result.inserted_id), tenant_id)
        created_job['_id'] = str(created_job['_id'])
        JobDescription(created_job,vector_db).run()
        return {
            'success': True,
            'job': created_job
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating job: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put('/{job_id}')
async def update_job(
    job_id: str,
    job_data: JobUpdate,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        data = job_data.dict(exclude_unset=True)
        
        # Update job
        result = mongodb.update_job(job_id, tenant_id, data)
        
        if not result:
            raise HTTPException(status_code=404, detail='Job not found')
            
        # Get updated job
        updated_job = mongodb.get_job(job_id, tenant_id)
        updated_job['_id'] = str(updated_job['_id'])
        
        return {
            'success': True,
            'job': updated_job
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating job: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete('/{job_id}')
async def delete_job(
    job_id: str,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Delete job
        result = mongodb.delete_job(job_id, tenant_id)
        
        if not result:
            raise HTTPException(status_code=404, detail='Job not found')
            
        return {
            'success': True,
            'message': 'Job deleted successfully'
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting job: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# Job Assignment Endpoints
@router.post('/{job_id}/assign')
async def assign_job_to_user(
    job_id: str,
    assignment_data: JobAssignment,
    request: Request,
    tenant: dict = require_tenant(),
    current_user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        user_id = assignment_data.userId
        
        # Verify the job exists
        job = mongodb.get_job(job_id, tenant_id)
        if not job:
            raise HTTPException(status_code=404, detail='Job not found')
            
        # Verify the user exists and has HIRING_MANAGER role
        user = mongodb.get_user_by_id(user_id, tenant_id)
        if not user:
            raise HTTPException(status_code=404, detail='User not found')
            
        if user['role'] != 'HIRING_MANAGER':
            raise HTTPException(status_code=400, detail='User must have HIRING_MANAGER role')
            
        # Create the assignment
        result = mongodb.assign_job_to_user(
            tenant_id, 
            job_id, 
            user_id, 
            current_user['email']
        )
        
        return {
            'success': True,
            'message': 'Job assigned successfully'
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error assigning job: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get('/{job_id}/assignment')
async def get_job_assignment_endpoint(
    job_id: str,
    request: Request,
    tenant: dict = require_tenant(),
    current_user: dict = Depends(get_current_user)
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Verify the job exists
        job = mongodb.get_job(job_id, tenant_id)
        if not job:
            raise HTTPException(status_code=404, detail='Job not found')
        
        # Check access based on user role
        if current_user['role'] == 'HR':
            # HR can see any assignment
            pass
        elif current_user['role'] == 'HIRING_MANAGER':
            # Check if this job is assigned to the hiring manager
            user_id = str(current_user['_id'])  # Ensure user_id is a string
            assignment = mongodb.get_job_assignment(tenant_id, job_id)
            if not assignment or assignment['userId'] != user_id:
                logger.info(f"Access denied for user {user_id} to assignment {job_id}. Assignment: {assignment}")
                raise HTTPException(status_code=403, detail='Access denied - job not assigned to you')
        else:
            raise HTTPException(status_code=403, detail='Access denied')
            
        assignment = mongodb.get_job_assignment(tenant_id, job_id)
        
        return {
            'success': True,
            'assignment': assignment
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting job assignment: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete('/{job_id}/unassign')
async def remove_job_assignment(
    job_id: str,
    request: Request,
    tenant: dict = require_tenant(),
    user: dict = require_role('HR')
):
    try:
        tenant_id = get_tenant_id(request)
        
        # Verify the job exists
        job = mongodb.get_job(job_id, tenant_id)
        if not job:
            raise HTTPException(status_code=404, detail='Job not found')
            
        # Remove any assignment for this job (since there's only one)
        result = mongodb.db.jobAccess.delete_many({
            'tenantId': tenant_id,
            'jobId': job_id
        })
        
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail='No assignment found for this job')
            
        return {
            'success': True,
            'message': 'Job assignment removed successfully'
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing job assignment: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post('/answer')
async def analyze_resume_endpoint(
    conversation: Annotated[Conversation,Body()],
    vector_db: Annotated[QdrantClient, Depends(get_vector_db)],
    jobId: str =  Query(...)
):
    try:
        import json
        
        # Get the answer from the Answer class
        message = Answer(jobId, vector_db, conversation).create_answer()
        
        # Try to parse the content as JSON if it looks like a JSON array
        content = message.content
        try:
            if isinstance(content, str):
                content_stripped = content.strip()
                # Handle the "no matches" response
                if "I don't find the matched resumes" in content_stripped:
                    content = []
                # Handle JSON array responses
                elif content_stripped.startswith('[') and content_stripped.endswith(']'):
                    parsed_content = json.loads(content_stripped)
                    content = parsed_content
        except (json.JSONDecodeError, AttributeError):
            # If parsing fails, keep the original content as string
            pass
        
        return {
            'id': message.id,
            'role': message.role,
            'content': content,
            'text_sources': message.text_sources
        }
        
    except Exception as e:
        logger.error(f"Error in answer endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))