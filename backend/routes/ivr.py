from fastapi import APIRouter, Request, HTTPException, Depends, Form, File, UploadFile
from fastapi.responses import Response as FastAPIResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any
from services.twilio_service import twilio_service
from services.deepgram_service import deepgram_service
from services.mongodb_service import mongodb
import logging
import asyncio
import json
from middleware.tenant_middleware import get_tenant_id, require_tenant
from datetime import datetime
from bson.objectid import ObjectId
from twilio.twiml.voice_response import VoiceResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/api/ivr', tags=['ivr'])

# Pydantic models
class CallRequest(BaseModel):
    phoneNumber: str

@router.post('/start')
async def start_call():
    """Initial TwiML response when call starts."""
    try:
        # Initial greeting
        response = twilio_service.generate_voice_response(
            "Hello! I'm your AI interview assistant. I'm calling from Factset for MBA job. I'll be asking you a few questions about your experience. "
            "Please speak clearly after the tone. You can say 'bye' at any time to end the call."
        )
        return FastAPIResponse(content=response, media_type='text/xml')
    except Exception as e:
        logger.error(f"Error in start_call: {str(e)}")
        return FastAPIResponse(content=str(twilio_service.generate_end_call_response()), media_type='text/xml')

@router.post('/handle-response')
async def handle_response(
    request: Request,
    SpeechResult: Optional[str] = Form('')
):
    """Handle user's speech response."""
    try:
        logger.info(f"Received speech: {SpeechResult}")
        
        response = twilio_service.handle_user_response(SpeechResult)
        return FastAPIResponse(content=response, media_type='text/xml')
    except Exception as e:
        logger.error(f"Error in handle_response: {str(e)}")
        return FastAPIResponse(content=str(twilio_service.generate_end_call_response()), media_type='text/xml')

@router.post('/call')
async def initiate_call(
    call_data: CallRequest,
    request: Request,
    tenant: dict = require_tenant()
):
    """Initiate a call to a candidate."""
    try:
        phone_number = call_data.phoneNumber
        
        if not phone_number:
            raise HTTPException(status_code=400, detail='Phone number is required')
            
        call_sid = twilio_service.make_call(phone_number)
        return {'success': True, 'callSid': call_sid}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error initiating call: {str(e)}")
        raise HTTPException(status_code=500, detail='Failed to initiate call')

@router.post('/start-interview')
async def start_interview(
    request: Request,
    CallSid: Optional[str] = Form(None),
    To: Optional[str] = Form(None)
):
    """Start an interview call with streaming enabled."""
    try:
        # Get call parameters
        call_sid = CallSid
        candidate_phone = To
        
        # Get candidate info from database
        tenant_id = 'acme-corp'

        print(f"Candidate phone: {candidate_phone}")
        print(f"Tenant id: {tenant_id}")

        candidate = mongodb.db.candidatesCollection.find_one({
            'tenantId': tenant_id,
            'candidatePhoneNumber': candidate_phone
        })
        
        if not candidate:
            response = twilio_service.generate_voice_response(
                "I'm sorry, but I couldn't find your candidate information. Please try again later."
            )
            return FastAPIResponse(content=response, media_type='text/xml')
        
        print(f"Candidate: {candidate}")
        
        # Get job info
        job = mongodb.db.jobs.find_one({
            '_id': ObjectId(candidate['jobId'])
        })
        
        if not job:
            response = twilio_service.generate_voice_response(
                "I'm sorry, but I couldn't find the job information. Please try again later."
            )
            return FastAPIResponse(content=response, media_type='text/xml')
        
        # Generate streaming response
        response = twilio_service.generate_stream_response(
            candidate['candidateName'],
            job['title']
        )
        return FastAPIResponse(content=response, media_type='text/xml')
        
    except Exception as e:
        logger.error(f"Error starting interview: {str(e)}")
        response = twilio_service.generate_voice_response(
            "I'm sorry, but there was an error starting the interview. Please try again later."
        )
        return FastAPIResponse(content=response, media_type='text/xml')

@router.post('/stream')
async def handle_stream(
    request: Request,
    candidate_name: Optional[str] = Form(None),
    job_title: Optional[str] = Form(None),
    SpeechResult: Optional[str] = Form(None),
    media: Optional[UploadFile] = File(None),
    MediaStream: Optional[UploadFile] = File(None)
):
    """Handle audio streaming for interview calls."""
    try:
        # Debug request information
        logger.info("=== Stream Request Debug ===")
        logger.info(f"Content-Type: {request.headers.get('Content-Type')}")
        logger.info(f"Request Method: {request.method}")
        logger.info("=========================")
        
        logger.info(f"Received stream request for {candidate_name} - {job_title}")
        
        # Check for speech recognition result
        if SpeechResult:
            logger.info(f"Received speech result: {SpeechResult}")
            
            # Get response from OpenAI
            response = twilio_service.handle_stream_message({
                'channel': {
                    'alternatives': [{
                        'transcript': SpeechResult
                    }]
                }
            })
            
            if response:
                logger.info("Generated TwiML response")
                return FastAPIResponse(content=response, media_type='text/xml')
        
        # If no speech result, continue with audio streaming
        # Set up callback for transcriptions
        async def handle_transcription(data):
            try:
                logger.info("Processing transcription")
                response = twilio_service.handle_stream_message(data)
                if response:
                    logger.info("Generated TwiML response")
                    return FastAPIResponse(content=response, media_type='text/xml')
                return None
            except Exception as e:
                logger.error(f"Error in transcription handler: {str(e)}")
                return FastAPIResponse(
                    content=twilio_service.generate_voice_response(
                        "I'm sorry, but there was an error processing your response. Please try again."
                    ),
                    media_type='text/xml'
                )
        
        # Connect to Deepgram
        await deepgram_service.connect(handle_transcription)
        
        # Get audio data from the request
        audio_data = None
        
        if media:
            logger.info("Found 'media' in files")
            audio_data = await media.read()
        elif MediaStream:
            logger.info("Found 'MediaStream' in files")
            audio_data = await MediaStream.read()
        else:
            # Try to get raw data from request body
            body = await request.body()
            if body:
                logger.info("Processing raw data")
                audio_data = body
        
        if not audio_data:
            logger.warning("No audio data received")
            # Instead of returning an error, return a TwiML response to continue the call
            response = VoiceResponse()
            response.say("I'm listening. Please go ahead and speak.", voice='Polly.Amy')
            return FastAPIResponse(content=str(response), media_type='text/xml')
        
        logger.info(f"Processing {len(audio_data)} bytes of audio data")
        await deepgram_service.process_audio(audio_data)
        
        # Start receiving transcriptions
        await deepgram_service.receive_transcriptions()
        
        # Return a TwiML response to keep the call active
        response = VoiceResponse()
        response.say("I'm processing your response.", voice='Polly.Amy')
        return FastAPIResponse(content=str(response), media_type='text/xml')
        
    except Exception as e:
        logger.error(f"Error handling stream: {str(e)}")
        return FastAPIResponse(
            content=twilio_service.generate_voice_response(
                "I'm sorry, but there was an error processing your response. Please try again."
            ),
            media_type='text/xml'
        )
    finally:
        await deepgram_service.close()

@router.post('/call-status')
async def handle_call_status(
    request: Request,
    CallSid: Optional[str] = Form(None),
    CallStatus: Optional[str] = Form(None),
    To: Optional[str] = Form(None)
):
    """Handle call status updates."""
    try:
        logger.info(f"Call {CallSid} status: {CallStatus}")
        
        if CallStatus == 'completed':
            # Update candidate status in database
            tenant_id = get_tenant_id(request)
            mongodb.db.candidatesCollection.update_one(
                {
                    'tenantId': tenant_id,
                    'candidatePhoneNumber': To
                },
                {
                    '$set': {
                        'interviewStatus': 'completed',
                        'lastInterviewAt': datetime.utcnow()
                    }
                }
            )
        
        return FastAPIResponse(content='', status_code=200)
        
    except Exception as e:
        logger.error(f"Error handling call status: {str(e)}")
        return FastAPIResponse(content='', status_code=500) 