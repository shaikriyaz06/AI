import os
from dotenv import load_dotenv
import logging
import json
import websockets
import asyncio
from typing import Callable, Dict, Any

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

class DeepgramService:
    def __init__(self):
        self.api_key = os.getenv('DEEPGRAM_API_KEY')
        self.websocket = None
        self.callback = None
        self.is_connected = False
        
    async def connect(self, callback):
        """Connect to Deepgram WebSocket."""
        try:
            if self.is_connected:
                logger.info("Already connected to Deepgram WebSocket")
                return
                
            self.callback = callback
            self.websocket = await websockets.connect(
                'wss://api.deepgram.com/v1/listen',
                extra_headers={
                    'Authorization': f'Token {self.api_key}'
                }
            )
            self.is_connected = True
            logger.info("Connected to Deepgram WebSocket")
            
            # Send configuration message
            config = {
                "encoding": "linear16",
                "sample_rate": 8000,
                "channels": 1,
                "language": "en-US",
                "model": "nova-2",
                "smart_format": True,
                "interim_results": True
            }
            await self.websocket.send(json.dumps(config))
            logger.info("Sent Deepgram configuration")
            
        except Exception as e:
            logger.error(f"Error connecting to Deepgram: {str(e)}")
            self.is_connected = False
            raise
            
    async def process_audio(self, audio_data):
        """Process audio data through Deepgram."""
        try:
            if not self.is_connected or not self.websocket:
                logger.error("WebSocket not connected")
                raise Exception("WebSocket not connected")
                
            logger.info(f"Processing audio data: {len(audio_data)} bytes")
            await self.websocket.send(audio_data)
            logger.info("Audio data sent to Deepgram")
            
        except Exception as e:
            logger.error(f"Error processing audio: {str(e)}")
            self.is_connected = False
            raise
            
    async def receive_transcriptions(self):
        """Receive transcriptions from Deepgram."""
        try:
            if not self.is_connected or not self.websocket:
                logger.error("WebSocket not connected")
                raise Exception("WebSocket not connected")
                
            logger.info("Starting to receive transcriptions")
            while self.is_connected:
                try:
                    response = await self.websocket.recv()
                    data = json.loads(response)
                    logger.info(f"Received transcription: {data}")
                    
                    if self.callback:
                        await self.callback(data)
                        
                except websockets.exceptions.ConnectionClosed:
                    logger.info("Deepgram WebSocket connection closed")
                    self.is_connected = False
                    break
                except Exception as e:
                    logger.error(f"Error processing transcription: {str(e)}")
                    continue
                    
        except Exception as e:
            logger.error(f"Error in receive_transcriptions: {str(e)}")
            self.is_connected = False
            raise
            
    async def close(self):
        """Close the Deepgram WebSocket connection."""
        try:
            if self.websocket and self.is_connected:
                await self.websocket.close()
                self.is_connected = False
                logger.info("Closed Deepgram WebSocket connection")
        except Exception as e:
            logger.error(f"Error closing WebSocket: {str(e)}")
            self.is_connected = False
            raise

# Create a singleton instance
deepgram_service = DeepgramService() 