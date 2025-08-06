from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import logging
from middleware.tenant_middleware import get_tenant_id, require_tenant
from services.vapi_service import vapi_service
from services.mongodb_service import mongodb
from services.openai_service import summarize_job_description, ai_update_assistant_content
from services.email_service import send_interview_confirmation_email
from dataclasses import asdict
import json
from datetime import datetime, timedelta
import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from bson import ObjectId
import pytz

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/api/ivr_new', tags=['ivr-new'])

# Pydantic models
class OutboundCallRequest(BaseModel):
    phoneNumber: str
    jobId: str
    candidateId: str
    assistantOverrides: Optional[Dict[str, Any]] = {}

class AssistantUpdateRequest(BaseModel):
    field: str
    currentContent: str
    changeRequest: str

class ScheduleInterviewRequest(BaseModel):
    candidateId: str
    candidateEmailId: str
    interviewDate: str
    startTime: str
    endTime: str
    tenantId: Optional[str] = None


@router.post('/start')
async def make_outbound_call(
    call_data: OutboundCallRequest,
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        phone_number = call_data.phoneNumber
        job_id = call_data.jobId
        candidate_id = call_data.candidateId
        assistant_overrides = call_data.assistantOverrides

        tenant_id = get_tenant_id(request)
        features = mongodb.get_ivr_settings(tenant_id)
        tenant = mongodb.get_tenant(tenant_id)
        job = mongodb.get_job(job_id, tenant_id)
        job_summary = summarize_job_description(job.get('description'))
        candidate = mongodb.get_candidate(candidate_id, tenant_id)
        resume = mongodb.get_resume(candidate.get('resumeId'), tenant_id)

        # Prepare call configuration
        call_config = {
            "assistant_id": features.get('assistantId'),
            "phone_number_id": features.get('vapiPhoneNumberId'),
            "customer": {
                "number": phone_number,
            },
            "assistant_overrides": {
                "metadata": {
                    "candidateId": candidate_id,
                },
                "variableValues": {
                    "companyName": tenant.get('companyName'),
                    "jobTitle": job.get('title'),
                    "jobDescription": job.get('description'),
                    "jobSummary": job_summary,
                    "interviewType": "online",
                    "interviewDuration": "60 minutes",
                    "candidateFirstName": candidate.get('candidateName'),
                    "resumeText": resume.get('resumeText'),
                    "candidateId": candidate_id,
                    "tenantId": tenant_id,
                }
            }
        }

        # Add scheduling if provided
        if all([
            assistant_overrides.get('startDate'),
            assistant_overrides.get('endDate'),
            assistant_overrides.get('startTime'),
            assistant_overrides.get('endTime')
        ]):
            # Set all scheduling information in assistant overrides
            call_config['assistant_overrides']['variableValues'].update({
                'startDate': assistant_overrides['startDate'],
                'endDate': assistant_overrides['endDate'],
                'startTime': assistant_overrides['startTime'],
                'endTime': assistant_overrides['endTime']
            })

        # Add IVR questions if provided
        if assistant_overrides.get('ivrQuestions'):
            call_config['assistant_overrides']['variableValues']['ivrQuestions'] = assistant_overrides['ivrQuestions']

        # Add additional notes if provided
        if assistant_overrides.get('additionalNotes'):
            call_config['assistant_overrides']['variableValues']['additionalNotes'] = assistant_overrides['additionalNotes']

        # Add number of slots if provided
        if assistant_overrides.get('numberOfSlots'):
            call_config['assistant_overrides']['variableValues']['numberOfSlots'] = assistant_overrides['numberOfSlots']

        # Add interview duration if provided
        if assistant_overrides.get('interviewDuration'):
            call_config['assistant_overrides']['variableValues']['interviewDuration'] = f"{assistant_overrides['interviewDuration']} minutes"

        call = vapi_service.client.calls.create(**call_config)
        
        print(f"Outbound call initiated: {call.id}")
        return {'success': True, 'callSid': call.id}
    except Exception as error:
        print(f"Error making outbound call: {error}")
        raise HTTPException(status_code=500, detail=str(error))

@router.post('/callback/vapi')
async def vapi_callback(request: Request):
    try:
        data = await request.json()
        message = data.get('message', {})
        typeOfMessage = message.get('type')
        call = message.get('call', {})
        timestamp = message.get('timestamp', '')

        assistantOverrides = call.get('assistantOverrides', {})
        metadata = assistantOverrides.get('metadata', {})
        candidateId = metadata.get('candidateId')

        # Handle end-of-call-report specifically
        if typeOfMessage == 'end-of-call-report':
            summary = message.get('summary', '')
            analysis = message.get('analysis')
            summary = analysis.get('summary', '')
            endedReason = message.get('endedReason', '')
            success_evaluation = analysis.get('successEvaluation', '')
             
            print(f"Call Summary: {summary}")
            print(f"Success Evaluation: {success_evaluation}")
            print(f"Candidate ID: {candidateId}")
            print(f"Ended Reason: {endedReason}")
            print(f"Timestamp: {timestamp}")
             
                         # Determine if call was successful based on successEvaluation only
            call_successful = success_evaluation == 'true'
             
            ivr_status = "success" if call_successful else "failed"
             
            # Update candidate document if candidateId is available
            if candidateId:
                ivr_data = {
                    "status": ivr_status,
                    "summary": summary,
                    "endedReason": endedReason,
                    "calledAt": timestamp
                }
                 
                # Use MongoDB service to update candidate with IVR results only
                update_success = mongodb.update_candidate_ivr_results(
                    candidateId, 
                    ivr_data
                )
                 
                if not update_success:
                    print(f"Failed to update candidate {candidateId}")
            else:
                print("No candidateId found in callback data")

        return {'success': True}
    except Exception as error:
        print(f"Error in vapi_callback: {error}")
        raise HTTPException(status_code=500, detail=str(error))

@router.get('/get-assistant')
async def get_assistant(
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        tenant_id = get_tenant_id(request)
        features = mongodb.get_ivr_settings(tenant_id)
        assistant_id = features.get('assistantId')
        assistant = vapi_service.get_assistant(assistant_id)

        # json_data = json.dumps(asdict(assistant), indent=2, default=str)
        print("Assistant_1: ", assistant)
        return {'success': True, 'assistant': assistant}
    except Exception as error:
        print(f"Error in get_assistant: {error}")
        raise HTTPException(status_code=500, detail=str(error))

@router.get('/assistants')
async def get_assistants(
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        # Get IVR settings using MongoDB service
        tenant_id = get_tenant_id(request)
        ivr_settings = mongodb.get_ivr_settings(tenant_id)
        assistant_ids = ivr_settings.get('assistants', [])
        
        if not assistant_ids:
            return {'success': True, 'assistants': []}
        
        assistants = []
        for assistant_id in assistant_ids:
            try:
                assistant = vapi_service.get_assistant(assistant_id)
                assistants.append(assistant)
            except Exception as e:
                print(f"Error fetching assistant {assistant_id}: {e}")
                continue
        
        return {'success': True, 'assistants': assistants}
    except Exception as error:
        print(f"Error in get_assistants: {error}")
        raise HTTPException(status_code=500, detail=str(error))

@router.get('/assistant/{assistant_id}')
async def get_assistant_details(
    assistant_id: str,
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        assistant = vapi_service.get_assistant(assistant_id)
        return {'success': True, 'assistant': assistant}
    except Exception as error:
        print(f"Error in get_assistant_details: {error}")
        raise HTTPException(status_code=500, detail=str(error))

@router.post('/assistant/{assistant_id}/update-content')
async def update_assistant_content(
    assistant_id: str,
    update_data: AssistantUpdateRequest,
    request: Request,
    tenant: dict = require_tenant()
):
    try:
        field = update_data.field
        current_content = update_data.currentContent
        change_request = update_data.changeRequest
        
        # Use OpenAI service to update the content
        updated_content = ai_update_assistant_content(
            current_content,
            change_request,
            field
        )
        
        # Update the assistant in VAPI
        updated_assistant = vapi_service.update_assistant(
            assistant_id,
            field,
            updated_content
        )
        
        return {'success': True, 'updatedContent': updated_content, 'assistant': updated_assistant}
    except Exception as error:
        print(f"Error in update_assistant_content: {error}")
        raise HTTPException(status_code=500, detail=str(error))

@router.post('/scheduleInterviewAndEmail')
async def schedule_interview_and_email(schedule_data: ScheduleInterviewRequest):
    try:
        print(f"Data from scheduleInterviewAndEmail: {schedule_data.dict()}")
        
        candidate_id = schedule_data.candidateId
        candidate_email = schedule_data.candidateEmailId
        interview_date = schedule_data.interviewDate
        start_time = schedule_data.startTime
        end_time = schedule_data.endTime
        tenantId = schedule_data.tenantId
        
        if not all([candidate_id, candidate_email, interview_date, start_time, end_time]):
            error_msg = 'Missing required fields'
            print(error_msg)
            raise HTTPException(status_code=400, detail=error_msg)
        
        # Get candidate details using just the candidate_id
        # We'll search across all tenants since tenantId is not required
        candidate = None
        job = None
        
        # Find candidate across all tenants
        try:
            candidate = mongodb.db.candidatesCollection.find_one({'_id': ObjectId(candidate_id)})
            if candidate:
                job = mongodb.db.jobs.find_one({'_id': ObjectId(candidate.get('jobId'))})
        except Exception as e:
            error_msg = f"Error finding candidate/job: {e}"
            print(error_msg)
            raise Exception(error_msg)
        
        if not candidate:
            error_msg = 'Candidate not found'
            print(error_msg)
            raise Exception(error_msg)
        if not job:
            error_msg = 'Job not found'
            print(error_msg)
            raise Exception(error_msg)
        
        # Create datetime objects with proper timezone handling
        # Assuming the input times are in the user's local timezone (IST in this case)
        local_tz = pytz.timezone('Asia/Kolkata')  # IST timezone
        
        # Create naive datetime first
        start_datetime_naive = datetime.strptime(f"{interview_date} {start_time}", "%Y-%m-%d %H:%M")
        end_datetime_naive = datetime.strptime(f"{interview_date} {end_time}", "%Y-%m-%d %H:%M")
        
        # Localize to IST (or use the appropriate timezone for your application)
        start_datetime = local_tz.localize(start_datetime_naive)
        end_datetime = local_tz.localize(end_datetime_naive)
        
        print(f"Original times - Start: {start_time}, End: {end_time}")
        print(f"Timezone aware times - Start: {start_datetime}, End: {end_datetime}")
        
        # Track success of operations (for response data)
        calendar_success = False
        email_success = False
        
        # 1. Schedule Google Calendar event first (required)
        calendar_event = None
        try:
            if not tenantId:
                error_msg = "No tenantId found in candidate data, calendar creation required"
                print(error_msg)
                raise Exception(error_msg)
            else:
                print(f"Candidate tenantId: {tenantId}")
                calendar_event = create_google_calendar_event(
                    candidate.get('candidateName'),
                    candidate_email,
                    job.get('title'),
                    start_datetime,
                    end_datetime,
                    tenantId,
                    candidate_id
                )
                print(f"Calendar event created: {calendar_event.get('id')}")
                calendar_success = True
        except Exception as e:
            error_msg = f"Error creating calendar event: {e}"
            print(error_msg)
            calendar_success = False
            raise Exception(error_msg)
        
        # 2. Send email (calendar scheduling was successful if we reach here)
        try:
            email_sent = send_interview_confirmation_email(
                candidate_email,
                candidate.get('candidateName'),
                job.get('title'),
                start_datetime,
                end_datetime,
                calendar_event.get('htmlLink') if calendar_event else None
            )
            if not email_sent:
                error_msg = "Failed to send email"
                print(error_msg)
                email_success = False
                raise Exception(error_msg)
            else:
                email_success = True
                print(f"Email sent to {candidate_email}")
        except Exception as e:
            error_msg = f"Error sending email: {e}"
            print(error_msg)
            email_success = False
            raise Exception(error_msg)
        
        # If we reach here, both calendar and email were successful
        candidate_status = "ivr_interview_scheduled_success"
        overall_success = True
        
        # 3. Update candidate status with interview details
        try:
            interview_data = {
                "scheduled": overall_success,
                "scheduledAt": datetime.utcnow(),
                "interviewDate": interview_date,
                "startTime": start_time,
                "endTime": end_time,
                "calendarEventLink": calendar_event.get('hangoutLink') if calendar_event else None,
                "bookedBy": "automated"
            }
            
            # Use MongoDB service to update candidate
            update_success = mongodb.update_candidate_interview_schedule(
                candidate_id, 
                interview_data,
                candidate_status
            )
            
            if update_success:
                print(f"Successfully updated candidate {candidate_id} with interview details and status: {candidate_status}")
            else:
                error_msg = f"Failed to update candidate {candidate_id}"
                print(error_msg)
                raise Exception(error_msg)
                
        except Exception as e:
            error_msg = f"Error updating candidate: {e}"
            print(error_msg)
            raise Exception(error_msg)
        
        # If we reach here, everything was successful
        return {
            'success': True, 
            'calendarEvent': calendar_event.get('id') if calendar_event else None,
            'meetLink': calendar_event.get('hangoutLink') if calendar_event else None,
            'emailSent': email_success,
            'calendarCreated': calendar_success,
            'candidateStatus': candidate_status
        }
        
    except HTTPException:
        raise
    except Exception as error:
        print(f"Error in schedule_interview_and_email: {error}")
        
        # Update candidate status to failed due to exception
        if candidate_id:
            try:
                mongodb.update_candidate_interview_schedule(
                    candidate_id, 
                    {
                        "scheduled": False,
                        "scheduledAt": datetime.utcnow(),
                        "errorMessage": str(error),
                        "bookedBy": "automated"
                    },
                    "ivr_interview_scheduled_failed"
                )
                print(f"Updated candidate {candidate_id} status to failed due to exception")
            except Exception as update_error:
                print(f"Failed to update candidate status on exception: {update_error}")
        
        # Re-raise the exception instead of returning success: false
        raise HTTPException(status_code=500, detail=f"Error in schedule_interview_and_email: {error}")

def create_google_calendar_event(candidate_name, candidate_email, job_title, start_datetime, end_datetime, tenant_id, candidate_id):
    """Create a Google Calendar event for the interview"""
    try:
        print(f"Looking for calendar credentials for tenant_id: {tenant_id}")
        
        # Get calendar credentials from MongoDB using mongodb service
        calendar_data = mongodb.get_calendar_credentials(tenant_id)
        print(f"Calendar data found: {calendar_data is not None}")
        
        if not calendar_data:
            error_msg = f"No calendar credentials found for tenant: {tenant_id}"
            print(error_msg)
            # Let's also check what's actually in the collection
            all_creds = list(mongodb.db.calendarCredentials.find({}))
            print(f"All calendar credentials in collection: {len(all_creds)} documents")
            for cred in all_creds:
                print(f"  - Document tenant field: {cred.get('tenantId', 'NO_TENANT_ID')} (document: {list(cred.keys())})")
            raise Exception(error_msg)
        
        print(f"Calendar credentials found for tenant {tenant_id}")
        
        # Create credentials object
        creds = Credentials(
            token=calendar_data.get('access_token'),
            refresh_token=calendar_data.get('refresh_token'),
            client_id=calendar_data.get('client_id'),
            client_secret=calendar_data.get('client_secret'),
            token_uri=calendar_data.get('token_uri'),
            scopes=calendar_data.get('scopes')
        )
        
        # Build the service
        service = build('calendar', 'v3', credentials=creds)
        
        # Create event with Google Meet
        event = {
            'summary': f'Interview: {job_title} - {candidate_name}',
            'description': f'Interview with {candidate_name} for the position of {job_title}',
            'start': {
                'dateTime': start_datetime.isoformat(),
                'timeZone': 'Asia/Kolkata',  # Use IST timezone instead of UTC
            },
            'end': {
                'dateTime': end_datetime.isoformat(),
                'timeZone': 'Asia/Kolkata',  # Use IST timezone instead of UTC
            },
            'attendees': [
                {'email': candidate_email},
            ],
            'reminders': {
                'useDefault': False,
                'overrides': [
                    {'method': 'email', 'minutes': 24 * 60},  # 1 day before
                    {'method': 'popup', 'minutes': 15},       # 15 minutes before
                ],
            },
            'conferenceData': {
                'createRequest': {
                    'requestId': f'meet-{candidate_id}-{int(datetime.now().timestamp())}',
                    'conferenceSolutionKey': {'type': 'hangoutsMeet'}
                }
            },
        }
        
        # Insert the event with conference data support
        event_result = service.events().insert(calendarId='primary', body=event, conferenceDataVersion=1).execute()
        print(f"Calendar event created successfully: {event_result.get('id')}")
        print(f"Google Meet link: {event_result.get('hangoutLink', 'No meet link generated')}")
        return event_result
        
    except Exception as e:
        error_msg = f"Error creating Google Calendar event: {e}"
        print(error_msg)
        raise Exception(error_msg)