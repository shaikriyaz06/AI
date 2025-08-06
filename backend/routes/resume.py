from fastapi import APIRouter, Request, HTTPException, Depends, UploadFile, File, Form
from pydantic import BaseModel
from typing import Optional, List, Dict, Any, Annotated
from services.openai_service import (
    analyze_resume,
    get_feedback,
    extract_email_from_resume,
)
from services.email_service import send_email
from services.mongodb_service import mongodb, generate_content_hash
from middleware.tenant_middleware import require_tenant, get_tenant_id, require_feature
from utils.document import Document
from dependencies.db import get_vector_db
from qdrant_client import QdrantClient
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/resume", tags=["resume"])


# Pydantic models for request bodies
class AnalyzeResumeRequest(BaseModel):
    resume_text: str
    jobId: str
    fileName: Optional[str] = "resume.txt"


class SendEmailRequest(BaseModel):
    resume_text: str
    analysis: Dict[str, Any]


class FeedbackRequest(BaseModel):
    resume_text: str
    job_description: str


class BulkEmailRequest(BaseModel):
    resumes: List[Dict[str, Any]]


@router.post("/analyze")
async def analyze_resume_endpoint(
    request: Request,
    vector_db: Annotated[QdrantClient, Depends(get_vector_db)],
    resume_text: str = Form(...),
    jobId: str = Form(...),
    file: UploadFile = File(...),
    tenant: dict = require_tenant(),
):
    try:
        if not resume_text or not jobId:
            raise HTTPException(status_code=400, detail="Missing required fields")
        tenant_id = get_tenant_id(request)
        # Get job description
        job = mongodb.get_job(jobId, tenant_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        # Generate content hash
        content_hash = generate_content_hash(resume_text, job["description"])
        # Check if analysis already exists
        existing_resume = mongodb.db.resumesCollection.find_one(
            {"tenantId": tenant_id, "jobId": jobId, "contentHash": content_hash}
        )
        if existing_resume:
            # Get existing analysis from candidatesCollection
            existing_analysis = mongodb.db.candidatesCollection.find_one(
                {
                    "tenantId": tenant_id,
                    "jobId": jobId,
                    "resumeId": str(existing_resume["_id"]),
                }
            )
            resumeId = str(existing_resume["_id"])
            if existing_analysis:
                logger.info("Found existing analysis, returning cached result")
                return {"analysis": existing_analysis["analysis"]}
        # If no existing analysis, proceed with saving and analyzing
        resume_id = mongodb.save_resume(
            tenant_id=tenant_id,
            job_id=jobId,
            file_name=file.filename,
            resume_text=resume_text,
            content_hash=content_hash,
        )
        resumeId = resume_id
        document = Document(file, vector_db, job, resumeId)
        await document.run()
        # Get analysis from OpenAI
        analysis = analyze_resume(resume_text, job["description"])
        # Save candidate analysis
        mongodb.save_candidate_analysis(
            tenant_id=tenant_id,
            job_id=jobId,
            resume_id=resume_id,
            candidate_name=analysis["candidate_name"],
            candidate_phone_number=analysis["candidate_phone_number"],
            analysis=analysis,
        )
        return {"analysis": analysis}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error analyzing resume: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to analyze resume")


@router.post("/send-email")
async def send_email_endpoint(
    request_data: SendEmailRequest,
    request: Request,
    tenant: dict = require_tenant(),
    feature_check: bool = require_feature("candidatePipeline"),
):
    try:
        logger.info("Received email request")

        resume_text = request_data.resume_text
        analysis = request_data.analysis

        if not resume_text or not analysis:
            logger.error("Missing required fields")
            raise HTTPException(status_code=400, detail="Missing required fields")

        # Extract email from resume
        candidate_email = extract_email_from_resume(resume_text)
        if not candidate_email:
            logger.error("No email found in resume")
            raise HTTPException(status_code=400, detail="No email found in resume")

        # Prepare email content
        subject = "Congratulations! Your Application Has Been Shortlisted"
        body = f"""Dear Candidate,

We are pleased to inform you that your application has been shortlisted for further consideration. Your resume demonstrated an excellent match with our requirements, achieving a score of {analysis['score']}/100.

Key strengths in your application:
{chr(10).join(f"• {note}" for note in analysis['notes'])}

We will be in touch with you shortly to discuss the next steps in the hiring process.

Best regards,
The Hiring Team"""

        # Send email
        email_sent = send_email(candidate_email, subject, body)

        return {"success": email_sent, "email": candidate_email}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in send_email_endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/feedback")
async def get_feedback_endpoint(
    request_data: FeedbackRequest,
    request: Request,
    tenant: dict = require_tenant(),
    feature_check: bool = require_feature("resumeAnalysis"),
):
    try:
        logger.info("Received feedback request")

        resume_text = request_data.resume_text
        job_description = request_data.job_description

        if not resume_text or not job_description:
            logger.error("Missing required fields")
            raise HTTPException(status_code=400, detail="Missing required fields")

        feedback = get_feedback(resume_text, job_description)

        return {"feedback": feedback}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in get_feedback_endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/send-bulk-emails")
async def send_bulk_emails_endpoint(
    request_data: BulkEmailRequest,
    request: Request,
    tenant: dict = require_tenant(),
    feature_check: bool = require_feature("candidatePipeline"),
):
    try:
        resumes = request_data.resumes

        if not resumes:
            raise HTTPException(status_code=400, detail="No resumes provided")

        successful_emails = []
        failed_emails = []

        for resume_data in resumes:
            resume_text = resume_data.get("text")
            analysis = resume_data.get("analysis")

            if not resume_text or not analysis:
                continue

            try:
                # Extract email from resume text
                email = extract_email_from_resume(resume_text)
                if not email:
                    logger.warning(f"No email found in resume")
                    continue

                # Send congratulatory email
                subject = "Congratulations! You've Been Shortlisted"
                body = f"""Dear Candidate,

We are pleased to inform you that your application has been shortlisted for the position at Coursera. Your impressive qualifications and experience have caught our attention.

Your application stood out among others, particularly in the following areas:
{chr(10).join(f'- {note}' for note in analysis.get('notes', []))}

We will be in touch with you shortly regarding the next steps in our hiring process.

Best regards,
The Hiring Team"""

                email_sent = send_email(email, subject, body)

                if email_sent:
                    successful_emails.append(
                        {
                            "email": email,
                            "candidate_name": analysis.get("candidate_name", "Unknown"),
                            "score": analysis.get("score", 0),
                        }
                    )
                else:
                    failed_emails.append(
                        {
                            "email": email,
                            "candidate_name": analysis.get("candidate_name", "Unknown"),
                            "error": "Failed to send email",
                        }
                    )

            except Exception as e:
                logger.error(f"Error sending email to candidate: {str(e)}")
                failed_emails.append(
                    {
                        "email": email if "email" in locals() else "unknown",
                        "candidate_name": analysis.get("candidate_name", "Unknown")
                        if analysis
                        else "Unknown",
                        "error": str(e),
                    }
                )

        return {
            "successful_emails": successful_emails,
            "failed_emails": failed_emails,
            "total_processed": len(resumes),
            "successful_count": len(successful_emails),
            "failed_count": len(failed_emails),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in bulk email endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/job/{job_id}/analyses")
async def get_job_analyses_endpoint(
    job_id: str, request: Request, tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        analyses = mongodb.get_job_analyses(tenant_id, job_id)
        return {"analyses": analyses}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting job analyses: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
