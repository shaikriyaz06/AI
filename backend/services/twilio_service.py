from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse, Gather, Connect, Stream
import os
from dotenv import load_dotenv
import logging
from services.openai_service import get_chat_completion
import json

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

class TwilioService:
    def __init__(self):
        self.account_sid = os.getenv('TWILIO_ACCOUNT_SID')
        self.auth_token = os.getenv('TWILIO_AUTH_TOKEN')
        self.phone_number = os.getenv('TWILIO_PHONE_NUMBER')
        self.client = Client(self.account_sid, self.auth_token)
        self.deepgram_api_key = os.getenv('DEEPGRAM_API_KEY')
        
    def generate_voice_response(self, text: str) -> str:
        """Generate TwiML response for voice."""
        response = VoiceResponse()
        response.say(text, voice='Polly.Amy')
        return str(response)
    
    def generate_stream_response(self, candidate_name: str, job_title: str) -> str:
        """Generate TwiML response with streaming for real-time transcription."""
        response = VoiceResponse()
        
        # Add initial greeting
        response.say(f"Hello {candidate_name}, thank you for joining this interview for the {job_title} position. Let's begin.", voice='Polly.Amy')
        
        # Add a Gather element to listen for the candidate's response
        gather = Gather(
            input='speech',
            action=f"{os.getenv('BASE_URL')}/api/ivr/stream",
            method='POST',
            speech_timeout='auto',
            speech_model='phone_call',
            enhanced='true',
            language='en-US',
            hints=['experience', 'skills', 'background', 'education', 'work history']
        )
        
        # Add a prompt for the candidate
        gather.say("Please tell me about yourself and your experience.", voice='Polly.Amy')
        
        # Create Connect element for streaming
        connect = Connect()
        
        # Add Stream element for real-time transcription
        stream = Stream(url=f"{os.getenv('BASE_URL')}/api/ivr/stream")
        stream.parameter(name="candidate_name", value=candidate_name)
        stream.parameter(name="job_title", value=job_title)
        
        # Configure stream parameters
        stream.parameter(name="encoding", value="linear16")
        stream.parameter(name="sample_rate", value="8000")
        stream.parameter(name="channels", value="1")
        
        # Configure MediaStream
        stream.parameter(name="track", value="inbound_track")
        stream.parameter(name="name", value="interview_stream")
        
        connect.append(stream)
        gather.append(connect)
        response.append(gather)
        
        # If no input is received, reprompt
        response.say("I didn't hear anything. Please try again.", voice='Polly.Amy')
        response.redirect(f"{os.getenv('BASE_URL')}/api/ivr/start-interview")
        
        return str(response)
    
    def handle_stream_message(self, message: dict) -> str:
        """Handle incoming stream message from Deepgram."""
        try:
            # Extract transcription from message
            transcription = message.get('channel', {}).get('alternatives', [{}])[0].get('transcript', '')
            if not transcription:
                return None
                
            logger.info(f"Processing transcription: {transcription}")
                
            # Get response from OpenAI
            response = get_chat_completion([
                {
                    "role": "system", 
                    "content": """You are an AI interviewer conducting a job interview. 
                    Keep your responses concise, natural, and interview-appropriate. 
                    Focus on understanding the candidate's experience and skills.
                    If the candidate indicates they want to end the interview, respond with a polite closing message."""
                },
                {"role": "user", "content": transcription}
            ])
            
            # Generate TwiML response
            twiml_response = VoiceResponse()
            
            # Add the response
            twiml_response.say(response, voice='Polly.Amy')
            
            # Add another Gather to continue the conversation
            gather = Gather(
                input='speech',
                action=f"{os.getenv('BASE_URL')}/api/ivr/stream",
                method='POST',
                speech_timeout='auto',
                speech_model='phone_call',
                enhanced='true',
                language='en-US'
            )
            twiml_response.append(gather)
            
            return str(twiml_response)
            
        except Exception as e:
            logger.error(f"Error handling stream message: {str(e)}")
            return None
    
    def make_call(self, to_number: str) -> str:
        """Initiate a call to the specified number with streaming enabled."""
        try:
            base_url = os.getenv('BASE_URL')
            if not base_url:
                raise ValueError("BASE_URL environment variable is not set")
            
            print(f"Making call to {to_number}")
            call = self.client.calls.create(
                to=to_number,
                from_=self.phone_number,
                url=f"{base_url}/api/ivr/start-interview",
                status_callback=f"{base_url}/api/ivr/call-status",
                status_callback_event=['initiated', 'ringing', 'answered', 'completed'],
                status_callback_method='POST'
            )
            return call.sid
        except Exception as e:
            logger.error(f"Error making call: {str(e)}")
            raise

# Create a singleton instance
twilio_service = TwilioService() 