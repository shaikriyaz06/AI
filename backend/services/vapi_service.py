from vapi import Vapi
import os
import requests

class VapiService:
    def __init__(self):
        self.vapi_api_key = os.getenv('VAPI_API_KEY')
        self.client = Vapi(token=self.vapi_api_key)

    def get_vapi(self):
        return self.vapi_api_key
    
    def create_support_assistant(self):
        try:
            assistant = self.client.assistants.create(
                name="Factset Interview Assistant",
                model={
                    "provider": "openai",
                    "model": "gpt-4o",
                    "messages": [
                        {
                            "role": "system",
                            "content": self.system_prompt
                        }
                    ],
                },
                voice={
                    "provider": "vapi",
                    "voice_id": "Elliot"
                },
                first_message="Hi There! I'm Alex, and I will be screening you for the job at Amazon. Let's get started.",
            )
            return assistant
        except Exception as error:
            print(f"Error creating assistant: {error}")
            raise error

    def get_assistant(self, assistant_id):
        try:
            assistant = self.client.assistants.get(id=assistant_id)
            
            # Extract first message
            first_message = getattr(assistant, 'first_message', None)

            print("First Message: ", first_message)
            
            # Extract system prompt from model messages
            system_prompt = None
            if hasattr(assistant, 'model') and hasattr(assistant.model, 'messages'):
                for message in assistant.model.messages:
                    if hasattr(message, 'role') and message.role == 'system':
                        system_prompt = getattr(message, 'content', None)
                        break
            
            # Return formatted response
            return {
                'id': getattr(assistant, 'id', None),
                'name': getattr(assistant, 'name', None),
                'first_message': first_message,
                'system_prompt': system_prompt,
                'model': {
                    'provider': getattr(assistant.model, 'provider', None) if hasattr(assistant, 'model') else None,
                    'model': getattr(assistant.model, 'model', None) if hasattr(assistant, 'model') else None,
                },
                'voice': {
                    'provider': getattr(assistant.voice, 'provider', None) if hasattr(assistant, 'voice') else None,
                    'voice_id': getattr(assistant.voice, 'voice_id', None) if hasattr(assistant, 'voice') else None,
                } if hasattr(assistant, 'voice') else None,
            }
        except Exception as error:
            print(f"Error getting assistant: {error}")
            raise error

    def update_assistant(self, assistant_id, field_type, updated_content):
        """
        Update an assistant's content (first_message or system_prompt).
        
        Args:
            assistant_id (str): The ID of the assistant to update
            field_type (str): 'first_message' or 'system_prompt'
            updated_content (str): The new content
            
        Returns:
            dict: Updated assistant data
        """
        try:
            # First, get the current assistant to preserve other settings
            current_assistant = self.client.assistants.get(id=assistant_id)
            
            # Prepare update data based on field type
            if field_type == 'first_message':
                update_data = {
                    'first_message': updated_content
                }
            elif field_type == 'system_prompt':
                # For system prompt, we need to update the model messages
                messages = []
                if hasattr(current_assistant, 'model') and hasattr(current_assistant.model, 'messages'):
                    # Keep existing messages but update the system message
                    for message in current_assistant.model.messages:
                        if hasattr(message, 'role') and message.role == 'system':
                            messages.append({
                                'role': 'system',
                                'content': updated_content
                            })
                        else:
                            messages.append({
                                'role': getattr(message, 'role', ''),
                                'content': getattr(message, 'content', '')
                            })
                else:
                    # Create new system message if none exists
                    messages.append({
                        'role': 'system',
                        'content': updated_content
                    })
                
                update_data = {
                    'model': {
                        'provider': getattr(current_assistant.model, 'provider', 'openai') if hasattr(current_assistant, 'model') else 'openai',
                        'model': getattr(current_assistant.model, 'model', 'gpt-4o') if hasattr(current_assistant, 'model') else 'gpt-4o',
                        'messages': messages
                    }
                }
            else:
                raise ValueError(f"Invalid field_type: {field_type}")
            
            # Update the assistant
            updated_assistant = self.client.assistants.update(
                id=assistant_id,
                **update_data
            )
            
            print(f"Successfully updated assistant {assistant_id} {field_type}")
            return self.get_assistant(assistant_id)  # Return formatted response
            
        except Exception as error:
            print(f"Error updating assistant: {error}")
            raise error

# Create a singleton instance
vapi_service = VapiService() 