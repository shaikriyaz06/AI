import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import logging
from dotenv import load_dotenv
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

def send_email(to_email: str, subject: str, body: str) -> bool:
    """
    Send an email using SMTP.
    
    Args:
        to_email (str): Recipient's email address
        subject (str): Email subject
        body (str): Email body
        
    Returns:
        bool: True if email was sent successfully, False otherwise
    """
    try:
        # Get SMTP settings from environment variables
        smtp_server = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
        smtp_port = int(os.getenv('SMTP_PORT', '587'))
        smtp_username = os.getenv('SMTP_USERNAME')
        smtp_password = os.getenv('SMTP_PASSWORD')
        
        if not all([smtp_username, smtp_password]):
            logger.error("SMTP credentials not configured")
            return False
            
        # Create message
        msg = MIMEMultipart()
        msg['From'] = smtp_username
        msg['To'] = to_email
        msg['Subject'] = subject
        
        # Add body
        msg.attach(MIMEText(body, 'plain'))
        
        # Connect to SMTP server
        logger.info(f"Connecting to SMTP server: {smtp_server}:{smtp_port}")
        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()
        
        # Login
        logger.info(f"Logging in as: {smtp_username}")
        server.login(smtp_username, smtp_password)
        
        # Send email
        logger.info(f"Sending email to: {to_email}")
        server.send_message(msg)
        
        # Close connection
        server.quit()
        logger.info("Email sent successfully")
        return True
        
    except Exception as e:
        logger.error(f"Failed to send email: {str(e)}")
        return False

def create_interview_email_body(candidate_name: str, job_title: str, start_datetime: datetime, end_datetime: datetime, calendar_link: str = None) -> str:
    """
    Create interview confirmation email body.
    
    Args:
        candidate_name (str): Name of the candidate
        job_title (str): Title of the job position
        start_datetime (datetime): Interview start time
        end_datetime (datetime): Interview end time
        calendar_link (str, optional): Link to calendar event
        
    Returns:
        str: Formatted email body
    """
    body = f"""Dear {candidate_name},

Great news! Your interview has been scheduled.

Position: {job_title}
Date: {start_datetime.strftime('%B %d, %Y')}
Time: {start_datetime.strftime('%I:%M %p')} - {end_datetime.strftime('%I:%M %p')}

{f'Calendar Link: {calendar_link}' if calendar_link else ''}

Please make sure to be available at the scheduled time. If you need to reschedule, please contact us as soon as possible.

We look forward to speaking with you!

Best regards,
Hiring Team"""

    return body

def send_interview_confirmation_email(candidate_email: str, candidate_name: str, job_title: str, start_datetime: datetime, end_datetime: datetime, calendar_link: str = None) -> bool:
    """
    Send interview confirmation email to candidate.
    
    Args:
        candidate_email (str): Candidate's email address
        candidate_name (str): Name of the candidate
        job_title (str): Title of the job position
        start_datetime (datetime): Interview start time
        end_datetime (datetime): Interview end time
        calendar_link (str, optional): Link to calendar event
        
    Returns:
        bool: True if email was sent successfully, False otherwise
    """
    try:
        subject = f'Interview Scheduled - {job_title}'
        body = create_interview_email_body(candidate_name, job_title, start_datetime, end_datetime, calendar_link)
        return send_email(candidate_email, subject, body)
    except Exception as e:
        logger.error(f"Failed to send interview confirmation email: {str(e)}")
        return False 