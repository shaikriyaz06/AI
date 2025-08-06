from pymongo import MongoClient
from dotenv import load_dotenv
import os
import logging
from datetime import datetime
from bson import ObjectId
import hashlib
from typing import Optional, Dict, Any, List
from pymongo.results import InsertOneResult, UpdateResult, DeleteResult

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def generate_content_hash(resume_text: str, job_description: str) -> str:
    """
    Generate a SHA-256 hash of the resume text and job description.
    This helps identify duplicate analyses.
    """
    content = f"{resume_text}{job_description}".encode('utf-8')
    return hashlib.sha256(content).hexdigest()

class MongoDBService:
    def __init__(self):
        self.client = MongoClient('mongodb+srv://syedzohaibak:ACXyI2tAPdjpsU3m@cluster0.yssqzmt.mongodb.net/')
        self.db = self.client['aiATSDB']  # Using correct database name
        self._setup_indexes()
        
    def _setup_indexes(self):
        """Set up indexes for collections"""
        try:
            # Create index for resumes collection
            self.db.resumesCollection.create_index([
                ("tenantId", 1),
                ("jobId", 1),
                ("contentHash", 1)
            ], unique=True)
            
            # Create index for candidates collection
            self.db.candidatesCollection.create_index([
                ("tenantId", 1),
                ("jobId", 1),
                ("resumeId", 1)
            ], unique=True)
            
            # Create index for job descriptions
            self.db.jobs.create_index([
                ("tenantId", 1),
                ("title", 1)
            ])
            
            # Create index for jobAccess collection
            self.db.jobAccess.create_index([
                ("tenantId", 1),
                ("jobId", 1),
                ("userId", 1)
            ], unique=True)
            
            logger.info("Successfully created indexes")
        except Exception as e:
            logger.error(f"Error creating indexes: {str(e)}")
            raise
        
    def get_tenant(self, tenant_id: str):
        return self.db.tenantsCollection.find_one({'tenantId': tenant_id})
        
    def get_tenant_features(self, tenant_id: str):
        # Get features from tenantsConfigCollection
        config = self.db.tenantsConfigCollection.find_one({'tenantId': tenant_id})
        return config.get('modules', {}) if config else {}
        
    def check_feature_access(self, tenant_id: str, feature: str) -> bool:
        features = self.get_tenant_features(tenant_id)
        return features.get(feature, False)
        
    def create_tenant(self, tenant_data: dict):
        return self.db.tenantsCollection.insert_one(tenant_data)
        
    def update_tenant_features(self, tenant_id: str, features: dict):
        return self.db.tenantsConfigCollection.update_one(
            {'tenantId': tenant_id},
            {'$set': {'modules': features}},
            upsert=True
        )
        
    def get_all_tenants(self):
        return list(self.db.tenantsCollection.find({}))
        
    def get_tenant_users(self, tenant_id: str) -> List[Dict]:
        """Get all users for a tenant"""
        return list(self.db.usersCollection.find({'tenantId': tenant_id}))

    def get_user_by_id(self, user_id: str, tenant_id: str) -> Optional[Dict]:
        """Get a user by ID and tenant ID"""
        try:
            return self.db.usersCollection.find_one({
                '_id': ObjectId(user_id),
                'tenantId': tenant_id
            })
        except:
            return None

    def get_user(self, email: str, tenant_id: str) -> Optional[Dict]:
        """Get a user by email and tenant ID"""
        return self.db.usersCollection.find_one({
            'email': email,
            'tenantId': tenant_id
        })

    def create_user(self, user_data: Dict) -> InsertOneResult:
        """Create a new user"""
        return self.db.usersCollection.insert_one(user_data)

    def update_user(self, user_id: str, update_data: Dict) -> UpdateResult:
        """Update a user"""
        return self.db.usersCollection.update_one(
            {'_id': ObjectId(user_id)},
            {'$set': update_data}
        )

    def delete_user(self, user_id: str) -> DeleteResult:
        """Delete a user"""
        return self.db.usersCollection.delete_one({'_id': ObjectId(user_id)})

    def get_users_by_role(self, tenant_id: str, role: str) -> List[Dict]:
        """Get all users for a tenant with a specific role"""
        return list(self.db.usersCollection.find({
            'tenantId': tenant_id,
            'role': role
        }))

    # Job Description Methods
    def get_jobs(self, tenant_id: str, filters: dict = None):
        query = {'tenantId': tenant_id}
        if filters:
            for key, value in filters.items():
                if value and value.strip():
                    query[key] = value
        return list(self.db.jobs.find(query))

    def get_job(self, job_id: str, tenant_id: str):
        return self.db.jobs.find_one({
            '_id': ObjectId(job_id),
            'tenantId': tenant_id
        })

    def create_job(self, job_data: dict):
        current_time = str(int(datetime.now().timestamp() * 1000))
        job_data['metadata'] = {
            'createdAt': current_time,
            'updatedAt': current_time,
            'createdBy': job_data.get('metadata', {}).get('createdBy', 'System'),
            'lastModifiedBy': job_data.get('metadata', {}).get('lastModifiedBy', 'System'),
            'isPublic': job_data.get('metadata', {}).get('isPublic', True),
            'version': 1
        }
        return self.db.jobs.insert_one(job_data)

    def update_job(self, job_id: str, tenant_id: str, job_data: dict):
        existing_job = self.get_job(job_id, tenant_id)
        if not existing_job:
            return None

        current_time = str(int(datetime.now().timestamp() * 1000))
        job_data['metadata'] = {
            'createdAt': existing_job['metadata']['createdAt'],
            'updatedAt': current_time,
            'createdBy': existing_job['metadata']['createdBy'],
            'lastModifiedBy': job_data.get('metadata', {}).get('lastModifiedBy', 'System'),
            'isPublic': job_data.get('metadata', {}).get('isPublic', True),
            'version': existing_job['metadata']['version'] + 1
        }

        result = self.db.jobs.update_one(
            {'_id': ObjectId(job_id), 'tenantId': tenant_id},
            {'$set': job_data}
        )
        return result

    def delete_job(self, job_id: str, tenant_id: str):
        return self.db.jobs.delete_one({
            '_id': ObjectId(job_id),
            'tenantId': tenant_id
        })

    def search_jobs(self, tenant_id: str, query: str = '', tags: list = None, skills: list = None):
        search_query = {'tenantId': tenant_id}
        if query:
            search_query['$or'] = [
                {'title': {'$regex': query, '$options': 'i'}},
                {'description': {'$regex': query, '$options': 'i'}},
                {'department': {'$regex': query, '$options': 'i'}}
            ]
        return list(self.db.jobs.find(search_query))

    def get_assigned_jobs_for_user(self, tenant_id: str, user_id: str, filters: dict = None):
        """Get jobs assigned to a specific user (typically a hiring manager)"""
        import logging
        logger = logging.getLogger(__name__)
        
        # Ensure user_id is a string for consistent comparison
        user_id = str(user_id)
        
        logger.info(f"Looking for job assignments for user {user_id} in tenant {tenant_id}")
        
        # Get job IDs assigned to this user
        assignments = list(self.db.jobAccess.find({
            'tenantId': tenant_id,
            'userId': user_id
        }))
        
        logger.info(f"Found {len(assignments)} assignments for user {user_id}")
        
        if not assignments:
            # Log all assignments for debugging
            all_assignments = list(self.db.jobAccess.find({'tenantId': tenant_id}))
            logger.info(f"All assignments in tenant {tenant_id}: {all_assignments}")
            return []
        
        # Extract job IDs
        job_ids = [ObjectId(assignment['jobId']) for assignment in assignments]
        logger.info(f"Job IDs for user {user_id}: {[str(jid) for jid in job_ids]}")
        
        # Build query for jobs
        query = {
            'tenantId': tenant_id,
            '_id': {'$in': job_ids}
        }
        
        # Apply additional filters
        if filters:
            for key, value in filters.items():
                if value and value.strip():
                    query[key] = value
        
        jobs = list(self.db.jobs.find(query))
        logger.info(f"Found {len(jobs)} jobs matching query for user {user_id}")
        
        return jobs

    # Job Access Methods
    def assign_job_to_user(self, tenant_id: str, job_id: str, user_id: str, assigned_by: str) -> InsertOneResult:
        """Assign a job to a user (typically a hiring manager). Only one user per job allowed."""
        # First, remove any existing assignment for this job
        self.db.jobAccess.delete_many({
            'tenantId': tenant_id,
            'jobId': job_id
        })
        
        # Then create the new assignment
        assignment_data = {
            'tenantId': tenant_id,
            'jobId': job_id,
            'userId': user_id,
            'assignedBy': assigned_by,
            'assignedAt': datetime.utcnow()
        }
        return self.db.jobAccess.insert_one(assignment_data)

    def get_job_assignments(self, tenant_id: str, job_id: str) -> List[Dict]:
        """Get all users assigned to a specific job"""
        assignments = list(self.db.jobAccess.find({
            'tenantId': tenant_id,
            'jobId': job_id
        }))
        
        # Convert ObjectIds to strings and populate user details
        for assignment in assignments:
            # Convert ObjectId fields to strings
            if '_id' in assignment:
                assignment['_id'] = str(assignment['_id'])
            if 'userId' in assignment:
                assignment['userId'] = str(assignment['userId'])
            if 'jobId' in assignment:
                assignment['jobId'] = str(assignment['jobId'])
            
            user = self.get_user_by_id(assignment['userId'], tenant_id)
            if user:
                assignment['user'] = {
                    '_id': str(user['_id']),
                    'name': user['name'],
                    'email': user['email'],
                    'role': user['role']
                }
        
        return assignments

    def get_job_assignment(self, tenant_id: str, job_id: str) -> Optional[Dict]:
        """Get the single user assigned to a specific job"""
        assignment = self.db.jobAccess.find_one({
            'tenantId': tenant_id,
            'jobId': job_id
        })
        
        if assignment:
            # Convert ObjectId fields to strings
            if '_id' in assignment:
                assignment['_id'] = str(assignment['_id'])
            if 'userId' in assignment:
                assignment['userId'] = str(assignment['userId'])
            if 'jobId' in assignment:
                assignment['jobId'] = str(assignment['jobId'])
            
            # Populate user details
            user = self.get_user_by_id(assignment['userId'], tenant_id)
            if user:
                assignment['user'] = {
                    '_id': str(user['_id']),
                    'name': user['name'],
                    'email': user['email'],
                    'role': user['role']
                }
        
        return assignment

    def get_user_job_assignments(self, tenant_id: str, user_id: str) -> List[Dict]:
        """Get all jobs assigned to a specific user"""
        assignments = list(self.db.jobAccess.find({
            'tenantId': tenant_id,
            'userId': user_id
        }))
        
        # Convert ObjectIds to strings and populate job details
        for assignment in assignments:
            # Convert ObjectId fields to strings
            if '_id' in assignment:
                assignment['_id'] = str(assignment['_id'])
            if 'userId' in assignment:
                assignment['userId'] = str(assignment['userId'])
            if 'jobId' in assignment:
                assignment['jobId'] = str(assignment['jobId'])
            
            job = self.get_job(assignment['jobId'], tenant_id)
            if job:
                assignment['job'] = {
                    '_id': str(job['_id']),
                    'title': job['title'],
                    'department': job['department'],
                    'status': job['status']
                }
        
        return assignments

    def remove_job_assignment(self, tenant_id: str, job_id: str, user_id: str) -> DeleteResult:
        """Remove a job assignment"""
        return self.db.jobAccess.delete_one({
            'tenantId': tenant_id,
            'jobId': job_id,
            'userId': user_id
        })

    def get_all_job_assignments(self, tenant_id: str) -> List[Dict]:
        """Get all job assignments for a tenant"""
        assignments = list(self.db.jobAccess.find({'tenantId': tenant_id}))
        
        # Convert ObjectIds to strings and populate user and job details
        for assignment in assignments:
            # Convert ObjectId fields to strings
            if '_id' in assignment:
                assignment['_id'] = str(assignment['_id'])
            if 'userId' in assignment:
                assignment['userId'] = str(assignment['userId'])
            if 'jobId' in assignment:
                assignment['jobId'] = str(assignment['jobId'])
            
            user = self.get_user_by_id(assignment['userId'], tenant_id)
            job = self.get_job(assignment['jobId'], tenant_id)
            
            if user:
                assignment['user'] = {
                    '_id': str(user['_id']),
                    'name': user['name'],
                    'email': user['email'],
                    'role': user['role']
                }
            
            if job:
                assignment['job'] = {
                    '_id': str(job['_id']),
                    'title': job['title'],
                    'department': job['department'],
                    'status': job['status']
                }
        
        return assignments

    def save_resume(
        self,
        tenant_id: str,
        job_id: str,
        file_name: str,
        resume_text: str,
        content_hash: str
    ) -> str:
        """
        Save resume to resumesCollection.
        Returns the resume ID if successful.
        """
        try:
            document = {
                "tenantId": tenant_id,
                "jobId": job_id,
                "fileName": file_name,
                "resumeText": resume_text,
                "contentHash": content_hash,
                "uploadedAt": datetime.utcnow()
            }
            
            # Use update_one with upsert to handle duplicates
            result = self.db.resumesCollection.update_one(
                {
                    "tenantId": tenant_id,
                    "jobId": job_id,
                    "contentHash": content_hash
                },
                {"$set": document},
                upsert=True
            )
            
            # Get the resume ID (either existing or newly created)
            resume = self.db.resumesCollection.find_one({
                "tenantId": tenant_id,
                "jobId": job_id,
                "contentHash": content_hash
            })
            
            return str(resume['_id'])
            
        except Exception as e:
            logger.error(f"Error saving resume: {str(e)}")
            raise

    def get_resume(self, resume_id: str, tenant_id: str):
        return self.db.resumesCollection.find_one({
            '_id': ObjectId(resume_id),
            'tenantId': tenant_id
        })

    def save_candidate_analysis(
        self,
        tenant_id: str,
        job_id: str,
        resume_id: str,
        candidate_name: str,
        candidate_phone_number: str,
        analysis: dict
    ) -> None:
        """
        Save candidate analysis to candidatesCollection.
        """
        try:
            document = {
                "tenantId": tenant_id,
                "jobId": job_id,
                "resumeId": resume_id,
                "status": "analyzed",
                "candidateName": candidate_name,
                "candidatePhoneNumber": candidate_phone_number,
                "analysis": analysis,
                "analyzedAt": datetime.utcnow(),
                "pipeline": {
                    "currentSlotId": None,
                    "currentStage": None,
                    "progress": []
                }
            }
            
            # Use update_one with upsert to handle duplicates
            self.db.candidatesCollection.update_one(
                {
                    "tenantId": tenant_id,
                    "jobId": job_id,
                    "resumeId": resume_id
                },
                {"$set": document},
                upsert=True
            )
            
            logger.info(f"Saved candidate analysis for {candidate_name}")
            
        except Exception as e:
            logger.error(f"Error saving candidate analysis: {str(e)}")
            raise

    def get_job_analyses(self, tenant_id: str, job_id: str) -> list:
        """Get all resume analyses for a specific job"""
        try:
            query = {
                "tenantId": tenant_id,
                "jobId": job_id
            }
            print(f"Querying candidate analyses with: {query}")  # Debug log
            
            cursor = self.db.candidatesCollection.find(query)
            analyses = list(cursor)
            print(f"Found {len(analyses)} analyses")  # Debug log
            
            # Convert ObjectId to string for each analysis
            for analysis in analyses:
                analysis["_id"] = str(analysis["_id"])
                if "resumeId" in analysis:
                    analysis["resumeId"] = str(analysis["resumeId"])
            
            return analyses
        except Exception as e:
            print(f"MongoDB error in get_job_analyses: {str(e)}")  # Debug log
            return []

    def get_all_candidates(self, tenant_id: str) -> list:
        """
        Get all candidates for a specific tenant.
        """
        try:
            return list(self.db.candidatesCollection.find({
                "tenantId": tenant_id
            }))
        except Exception as e:
            logger.error(f"Error getting all candidates: {str(e)}")
            raise
    
    def get_candidate(self, candidate_id: str, tenant_id: str):
        return self.db.candidatesCollection.find_one({
            '_id': ObjectId(candidate_id),
            'tenantId': tenant_id
        })

    # Email Template Functions
    def get_email_templates(self, tenant_id: str):
        """Get all email templates for a tenant."""
        return list(self.db.emailTemplates.find({'tenantId': tenant_id}))

    def get_email_template(self, template_id: str, tenant_id: str):
        """Get a specific email template by ID."""
        return self.db.emailTemplates.find_one({
            '_id': template_id,
            'tenantId': tenant_id
        })

    def create_email_template(self, tenant_id: str, template_data: dict):
        """Create a new email template."""
        template = {
            'tenantId': tenant_id,
            'templateTag': template_data['templateTag'],
            'templateName': template_data['templateName'],
            'subject': template_data['subject'],
            'body': template_data['body'],
            'createdAt': datetime.utcnow(),
            'updatedAt': datetime.utcnow()
        }
        result = self.db.emailTemplates.insert_one(template)
        template['_id'] = result.inserted_id
        return template

    def update_email_template(self, template_id: str, tenant_id: str, update_data: dict):
        """Update an existing email template."""
        update_data['updatedAt'] = datetime.utcnow()
        result = self.db.emailTemplates.update_one(
            {
                '_id': template_id,
                'tenantId': tenant_id
            },
            {'$set': update_data}
        )
        return result.modified_count > 0

    def delete_email_template(self, template_id: str, tenant_id: str):
        """Delete an email template."""
        result = self.db.emailTemplates.delete_one({
            '_id': template_id,
            'tenantId': tenant_id
        })
        return result.deleted_count > 0

    def get_email_settings(self, tenant_id: str):
        """Get email settings for a tenant."""
        config = self.db.tenantsConfigCollection.find_one({'tenantId': tenant_id})
        return config.get('emailSettings', {}) if config else {}
        
    def update_email_settings(self, tenant_id: str, settings: dict):
        """Update email settings for a tenant."""
        return self.db.tenantsConfigCollection.update_one(
            {'tenantId': tenant_id},
            {'$set': {'emailSettings': settings}},
            upsert=True
        )
    
    def get_ivr_settings(self, tenant_id: str):
        """Get IVR settings for a tenant."""
        config = self.db.tenantsConfigCollection.find_one({'tenantId': tenant_id})
        return config.get('ivrSettings', {}) if config else {}

    def get_calendar_credentials(self, tenant_id: str):
        """Get Google Calendar credentials for a tenant."""
        return self.db.calendarCredentials.find_one({'tenantId': tenant_id})

    def save_calendar_credentials(self, tenant_id: str, credentials_data: dict):
        """Save or update Google Calendar credentials for a tenant."""
        credentials_data['updated_at'] = datetime.utcnow()
        return self.db.calendarCredentials.update_one(
            {'tenantId': tenant_id},
            {'$set': credentials_data},
            upsert=True
        )

    def delete_calendar_credentials(self, tenantId: str):
        """Delete Google Calendar credentials for a tenant."""
        return self.db.calendarCredentials.delete_one({'tenantId': tenantId})

    def get_interview_slots(self, tenantId: str, job_id: str = None) -> list:
        """Get interview slots, optionally filtered by job_id"""
        query = {"tenantId": tenantId}
        if job_id:
            query["jobId"] = job_id
        
        print(f"MongoDB query: {query}")  # Debug log
        cursor = self.db.interviewSlots.find(query)
        slots = list(cursor)
        print(f"Raw slots from MongoDB: {slots}")  # Debug log
        
        # Convert ObjectId to string for each slot
        for slot in slots:
            slot["_id"] = str(slot["_id"])
        return slots

    def get_interview_slot_by_id(self, slot_id: str, tenantId: str) -> dict:
        """Get a specific interview slot by ID"""
        slot = self.db.interviewSlots.find_one({
            "_id": ObjectId(slot_id),
            "tenantId": tenantId
        })
        if slot:
            slot["_id"] = str(slot["_id"])
        return slot

    def create_interview_slot(self, data: dict, tenantId: str) -> dict:
        """Create a new interview slot"""
        data["tenantId"] = tenantId
        data["created_at"] = datetime.utcnow()
        data["updated_at"] = datetime.utcnow()
        data["calendarId"] = "syedzohaibak@gmail.com" #TODO: Remove this later
        
        result = self.db.interviewSlots.insert_one(data)
        data["_id"] = str(result.inserted_id)  # Convert ObjectId to string
        return data

    def update_interview_slot(self, slot_id: str, data: dict, tenantId: str) -> dict:
        """Update an existing interview slot"""
        data["updated_at"] = datetime.utcnow()
        
        # Remove _id from update data if it exists
        if "_id" in data:
            del data["_id"]
        
        result = self.db.interviewSlots.find_one_and_update(
            {"_id": ObjectId(slot_id), "tenantId": tenantId},
            {"$set": data},
            return_document=True
        )
        if result:
            result["_id"] = str(result["_id"])
        return result

    def delete_interview_slot(self, slot_id: str, tenantId: str) -> bool:
        """Delete an interview slot"""
        result = self.db.interviewSlots.delete_one({
            "_id": ObjectId(slot_id),
            "tenantId": tenantId
        })
        return result.deleted_count > 0

    async def create_interview_slots_indexes(self):
        """Create indexes for interview slots collection"""
        await self.db.interviewSlots.create_index([
            ("tenantId", 1),
            ("jobId", 1)
        ])
        await self.db.interviewSlots.create_index([
            ("tenantId", 1),
            ("interviewerEmail", 1)
        ])
        await self.db.interviewSlots.create_index([
            ("tenantId", 1),
            ("dateRange.from", 1),
            ("dateRange.to", 1)
        ])

    def update_candidate_ivr_results(self, candidate_id: str, ivr_data: dict) -> bool:
        """
        Update candidate with IVR call results only.
        
        Args:
            candidate_id (str): The candidate ID
            ivr_data (dict): IVR data containing status, summary, endedReason, calledAt
            
        Returns:
            bool: True if update was successful, False otherwise
        """
        try:
            update_data = {
                "ivr": ivr_data
            }
            
            result = self.db.candidatesCollection.update_one(
                {"_id": ObjectId(candidate_id)},
                {"$set": update_data}
            )
            
            if result.modified_count > 0:
                logger.info(f"Successfully updated candidate {candidate_id} with IVR results")
                return True
            else:
                logger.warning(f"No candidate found with ID {candidate_id} or no changes made")
                return False
                
        except Exception as e:
            logger.error(f"Error updating candidate {candidate_id} with IVR results: {str(e)}")
            return False

    def update_candidate_interview_schedule(self, candidate_id: str, interview_data: dict, status: str = "ivr_interview_scheduled_success") -> bool:
        """
        Update candidate with interview scheduling details.
        
        Args:
            candidate_id (str): The candidate ID
            interview_data (dict): Interview data containing scheduled, scheduledAt, interviewDate, 
                                 startTime, endTime, calendarEventLink, bookedBy
            status (str): The candidate status (ivr_interview_scheduled_success or ivr_interview_scheduled_failed)
            
        Returns:
            bool: True if update was successful, False otherwise
        """
        try:
            update_data = {
                "$set": {
                    "interview": interview_data,
                    "status": status
                }
            }
            
            result = self.db.candidatesCollection.update_one(
                {"_id": ObjectId(candidate_id)},
                update_data
            )
            
            if result.modified_count > 0:
                logger.info(f"Successfully updated candidate {candidate_id} with interview schedule and status {status}")
                return True
            else:
                logger.warning(f"No candidate found with ID {candidate_id} or no changes made")
                return False
                
        except Exception as e:
            logger.error(f"Error updating candidate {candidate_id} with interview schedule: {str(e)}")
            return False

# Create a singleton instance
mongodb = MongoDBService() 