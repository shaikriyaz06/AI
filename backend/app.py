from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import os
from dotenv import load_dotenv
from routes.resume import router as resume_router
from routes.tenant import router as tenant_router
from routes.job_description import router as job_description_router
from routes.email_template import router as email_template_router
from routes.email_settings import router as email_settings_router
from routes.ivr import router as ivr_router
from routes.ivr_new import router as ivr_new_router
from routes.candidates import router as candidates_router
from routes.calendar import router as calendar_router
from routes.interview_slots import router as interview_slots_router
from services.mongodb_service import mongodb
from routes.collection import router as collection_router


# Load environment variables
load_dotenv()

# Initialize FastAPI app
app = FastAPI(title="AI ATS Backend", version="1.0.0")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Tenant-Id", "X-Tenant-ID", "X-User-Email"],
    expose_headers=["Content-Type", "Authorization", "X-Tenant-Id", "X-Tenant-ID", "X-User-Email"]
)

# Register routers (converted routes only)
app.include_router(resume_router)
app.include_router(tenant_router)
app.include_router(job_description_router)
app.include_router(email_template_router)
app.include_router(email_settings_router)
app.include_router(ivr_router)
app.include_router(candidates_router)
app.include_router(ivr_new_router)
app.include_router(calendar_router)
app.include_router(interview_slots_router)
app.include_router(collection_router)

# Health check endpoint
@app.get('/api/health')
async def health_check():
    return {
        'status': 'healthy',
        'message': 'Server is running'
    }

# Error handlers
@app.exception_handler(404)
async def not_found_handler(request, exc):
    return JSONResponse(
        status_code=404,
        content={
            'error': 'Not Found',
            'message': 'The requested resource was not found'
        }
    )

@app.exception_handler(500)
async def internal_error_handler(request, exc):
    return JSONResponse(
        status_code=500,
        content={
            'error': 'Internal Server Error',
            'message': 'An unexpected error occurred'
        }
    )

if __name__ == '__main__':
    import uvicorn
    port = int(os.getenv('PORT', 5001))
    uvicorn.run('app:app', host='0.0.0.0', port=port, reload=True) 