import os
from openai import OpenAI
from dotenv import load_dotenv
import json
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Initialize OpenAI client
client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))

def extract_email_from_resume(resume_text: str) -> str:
    """
    Extract email address from resume text using OpenAI.
    
    Args:
        resume_text (str): The text content of the resume
        
    Returns:
        str: Extracted email address or empty string if not found
    """
    try:
        response = client.chat.completions.create(
            model="gpt-4-turbo-preview",
            messages=[
                {"role": "system", "content": "You are a helpful assistant that extracts email addresses from resume text. Return only the email address, or an empty string if none found."},
                {"role": "user", "content": f"Extract the email address from this resume text:\n\n{resume_text}"}
            ],
            temperature=0
        )
        email = response.choices[0].message.content.strip()
        logger.info(f"Extracted email from resume: {email}")
        return email
    except Exception as e:
        logger.error(f"Error extracting email from resume: {str(e)}")
        return ""

def get_feedback(resume_text: str, job_description: str) -> str:
    """
    Generate feedback for improving the resume based on the job description.
    
    Args:
        resume_text (str): The text content of the resume
        job_description (str): The job description to match against
        
    Returns:
        str: Feedback for improving the resume
    """
    try:
        response = client.chat.completions.create(
            model="gpt-4-turbo-preview",
            messages=[
                {"role": "system", "content": "You are an expert resume reviewer and career coach. Your task is to provide specific, actionable feedback to help candidates improve their resumes to better match job descriptions."},
                {"role": "user", "content": f"Please analyze this resume against the job description and provide specific feedback on how to improve it. Focus on concrete suggestions that will make the resume more effective.\n\nResume:\n{resume_text}\n\nJob Description:\n{job_description}"}
            ],
            temperature=0
        )
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"Error generating feedback: {str(e)}")
        raise

def analyze_resume(resume_text: str, job_description: str) -> dict:
    """
    Analyze a resume against a job description using OpenAI's GPT-4.
    
    Args:
        resume_text (str): The text content of the resume
        job_description (str): The job description to match against
        
    Returns:
        dict: Analysis results including candidate_name, candidate_phone_number, score, breakdown, and notes
    """
    try:
        response = client.chat.completions.create(
            model="gpt-4-turbo-preview",
            messages=[
                {
                    "role": "system",
                    "content": """You are a hiring assistant. You will receive a Job Description (JD) and a Candidate Resume. 
Your job is to evaluate the resume and assign a score from 0 to 100 based on how well it matches the JD. 
Break down the score into: 
• Skills match (40 pts) 
• Years of experience match (20 pts) 
• Relevant projects or achievements (20 pts) 
• Education & Certifications (10 pts) 
• Bonus fit (e.g. location, notice period, etc) (10 pts) 

Also return 3-5 bullet points explaining your reasoning. Return only a JSON object like this: 

{
  "candidate_name": "John Doe",
  "candidate_phone_number": "1234567890",
  "score": 84,
  "breakdown": {
    "skill_match": 35,
    "experience_match": 15,
    "project_relevance": 18,
    "education": 8,
    "bonus_criteria": 8
  },
  "notes": [
    "Strong match in Node.js, Express, React",
    "4 years backend experience, matches minimum 3 years",
    "Deployed to AWS, aligns with cloud requirement",
    "Has Bachelor's in CS, no certifications",
    "Open to relocation – location match"
  ]
}"""
                },
                {
                    "role": "user",
                    "content": f"Please analyze this resume against the following job description:\n\nJOB DESCRIPTION:\n{job_description}\n\nRESUME:\n{resume_text}\n\nReturn your analysis as a JSON object with the candidate_name, candidate_phone_number, score, breakdown and notes."
                }
            ],
            temperature=0,
            response_format={ "type": "json_object" }
        )
        
        # Get the response content
        content = response.choices[0].message.content
        
        # Log the response for debugging
        logger.info(f"OpenAI Response: {content}")
        
        # Parse the JSON string into an object
        try:
            analysis = json.loads(content)
            return analysis
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {content}")
            raise Exception(f"Invalid JSON response from OpenAI: {str(e)}")

    except Exception as e:
        logger.error(f"Error analyzing resume: {str(e)}")
        raise

def get_chat_completion(messages: list) -> str:
    """
    Get chat completion from OpenAI for IVR responses.
    
    Args:
        messages (list): List of message objects with role and content
        
    Returns:
        str: Generated response from OpenAI
    """
    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=messages,
            temperature=0.7,
            max_tokens=150
        )
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"Error getting chat completion: {str(e)}")
        raise

def ai_update_assistant_content(current_content: str, change_request: str, field_type: str) -> str:
    """
    Update assistant content (first message or system prompt) based on user request.
    Preserves interpolated variables like {{companyName}}, {{jobTitle}}, etc.
    
    Args:
        current_content (str): Current content to be modified
        change_request (str): User's description of desired changes
        field_type (str): Type of content ('first_message' or 'system_prompt')
        
    Returns:
        str: Updated content with preserved variables
    """
    try:
        if field_type == 'first_message':
            system_prompt = """You are an expert at writing voice assistant first messages. Your task is to modify the provided first message based on the user's change request while strictly preserving ALL interpolated variables.

CRITICAL RULES:
1. NEVER remove or modify any variables in double curly braces like {{companyName}}, {{jobTitle}}, {{candidateFirstName}}, etc.
2. Keep the same variables in their appropriate contexts
3. Maintain a professional, conversational tone suitable for voice calls
4. Keep the message concise and clear
5. Ensure the message flows naturally when variables are replaced with actual values

The message should be appropriate for a voice assistant making outbound calls to candidates."""
        
        else:  # system_prompt
            system_prompt = """You are an expert at writing system prompts for voice assistants. Your task is to modify the provided system prompt based on the user's change request while strictly preserving ALL interpolated variables.

CRITICAL RULES:
1. NEVER remove or modify any variables in double curly braces like {{companyName}}, {{jobTitle}}, {{candidateFirstName}}, {{resumeText}}, etc.
2. Keep all existing variables in their appropriate contexts
3. Maintain clear, specific instructions for the AI assistant
4. Ensure the prompt guides the assistant to behave professionally and effectively
5. Keep instructions organized and easy to follow
6. The prompt should be comprehensive enough to handle various conversation scenarios

The system prompt should instruct a voice assistant on how to conduct professional recruitment calls."""

        response = client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Current content:\n{current_content}\n\nChange request:\n{change_request}\n\nPlease modify the content according to the change request while preserving ALL variables in double curly braces."}
            ],
            temperature=0.3,
            max_tokens=1000
        )
        
        return response.choices[0].message.content.strip()
        
    except Exception as e:
        logger.error(f"Error updating assistant content: {str(e)}")
        raise

def summarize_job_description(job_description: str) -> str:
        """
        Summarize a job description using OpenAI.
        
        Args:
            job_description (str): The job description to summarize
            
        Returns:
            str: Summarized job description
        """
        try:
            response = client.chat.completions.create(
                model="gpt-4-turbo-preview",
                messages=[
                    {
                        "role": "system",
                        "content": """Summarize this job description into few bullet points that can help a candidate understand the role. Avoid company marketing fluff."""
                    }
                ],
                temperature=0,
            )
            # Get the response content
            content = response.choices[0].message.content
            
            # Log the response for debugging
            logger.info(f"OpenAI Response: {content}")
            
            return content

        except Exception as e:
            logger.error(f"Error summarizing job description: {str(e)}")
            raise