from fastapi import APIRouter, Request, HTTPException, Depends, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from google.auth.transport.requests import Request as GoogleRequest
import os
import json
from datetime import datetime
from models.calendar_credentials import CalendarCredentials
from services.mongodb_service import mongodb
from middleware.tenant_middleware import require_tenant, get_tenant_id
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(prefix='/api', tags=['calendar'])

# Google OAuth2 configuration
GOOGLE_CLIENT_CONFIG = {
    "web": {
        "client_id": os.getenv("GOOGLE_CLIENT_ID"),
        "client_secret": os.getenv("GOOGLE_CLIENT_SECRET"),
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    }
}

SCOPES = ["https://www.googleapis.com/auth/calendar"]

def get_credentials(tenantId: str) -> Credentials:
    """Get stored credentials for a tenant."""
    creds_data = mongodb.get_calendar_credentials(tenantId)
    
    if not creds_data:
        return None
    
    creds = Credentials(
        token=creds_data['access_token'],
        refresh_token=creds_data['refresh_token'],
        token_uri=creds_data['token_uri'],
        client_id=creds_data['client_id'],
        client_secret=creds_data['client_secret'],
        scopes=creds_data['scopes']
    )
    
    # Refresh token if expired
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(GoogleRequest())
            # Update stored credentials with new access token
            mongodb.save_calendar_credentials(tenantId, {
                'access_token': creds.token,
                'refresh_token': creds.refresh_token,  # Keep refresh token
                'expiry': creds.expiry,
                'updated_at': datetime.utcnow()
            })
            logger.info(f"Successfully refreshed access token for tenant {tenantId}")
        except Exception as e:
            logger.error(f"Failed to refresh token for tenant {tenantId}: {str(e)}")
            return None
    
    return creds

@router.get('/calendar/google/auth-url')
async def get_auth_url(
    request: Request,
    redirect_uri: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    tenant: dict = require_tenant()
):
    tenantId = get_tenant_id(request)
    
    if not redirect_uri:
        raise HTTPException(status_code=400, detail="Missing redirect_uri")
    
    # Include tenant ID in state
    state_data = {
        'state': state,
        'tenantId': tenantId
    }
    state_json = json.dumps(state_data)
    
    flow = Flow.from_client_config(
        GOOGLE_CLIENT_CONFIG,
        scopes=SCOPES,
        redirect_uri=redirect_uri
    )
    
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
        state=state_json
    )
    
    return {"url": auth_url}

@router.get('/calendar/google/callback')
async def oauth_callback(
    code: Optional[str] = Query(None),
    state: Optional[str] = Query(None)
):
    if not all([code, state]):
        return RedirectResponse("http://localhost:5173/settings/calendar-integration?error=Missing required parameters")
    
    try:
        # Parse state to get tenant ID
        state_data = json.loads(state)
        tenantId = state_data.get('tenantId')
        
        if not tenantId:
            return RedirectResponse("http://localhost:5173/settings/calendar-integration?error=Invalid state")
        
        # Use the same redirect URI that was used in the auth request
        redirect_uri = "http://localhost:5173/settings/calendar-integration/callback"
        
        flow = Flow.from_client_config(
            GOOGLE_CLIENT_CONFIG,
            scopes=SCOPES,
            redirect_uri=redirect_uri
        )
        
        flow.fetch_token(code=code)
        credentials = flow.credentials
        
        # Debug logging
        logger.info(f"OAuth credentials received - refresh_token present: {credentials.refresh_token is not None}")
        if not credentials.refresh_token:
            logger.warning("No refresh token received. User may need to re-authorize or revoke access first.")
        
        # Store credentials in database
        calendar_creds = CalendarCredentials(
            tenantId=tenantId,
            access_token=credentials.token,
            refresh_token=credentials.refresh_token,
            token_uri=credentials.token_uri,
            client_id=credentials.client_id,
            client_secret=credentials.client_secret,
            scopes=credentials.scopes,
            expiry=credentials.expiry
        )
        
        mongodb.save_calendar_credentials(tenantId, calendar_creds.to_dict())
        
        # Redirect back to frontend
        return RedirectResponse(f"http://localhost:5173/settings/calendar-integration?success=true")
    except Exception as e:
        logger.error(f"Error in OAuth callback: {str(e)}")
        return RedirectResponse(f"http://localhost:5173/settings/calendar-integration?error={str(e)}")

@router.get('/calendar/google/status')
async def check_connection(
    request: Request,
    tenant: dict = require_tenant()
):
    tenantId = get_tenant_id(request)
    
    try:
        credentials = get_credentials(tenantId)
        if not credentials:
            return {"connected": False}
        
        # Test the connection by making a simple API call
        service = build('calendar', 'v3', credentials=credentials)
        service.calendarList().list(maxResults=1).execute()
        
        return {"connected": True}
    except Exception as e:
        logger.error(f"Error checking connection status: {str(e)}")
        return {"connected": False, "error": str(e)}

@router.post('/calendar/google/disconnect')
async def disconnect(
    request: Request,
    tenant: dict = require_tenant()
):
    tenantId = get_tenant_id(request)
    
    try:
        result = mongodb.delete_calendar_credentials(tenantId)
        
        if result.deleted_count > 0:
            return {"success": True}
        else:
            return {"success": False, "error": "No credentials found"}
    except Exception as e:
        logger.error(f"Error disconnecting Google Calendar: {str(e)}")
        return {"success": False, "error": str(e)} 