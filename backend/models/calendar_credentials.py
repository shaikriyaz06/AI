from datetime import datetime
from bson import ObjectId

class CalendarCredentials:
    def __init__(self, tenantId: str, access_token: str, refresh_token: str, token_uri: str, 
                 client_id: str, client_secret: str, scopes: list, expiry: datetime = None):
        self.tenantId = tenantId
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.token_uri = token_uri
        self.client_id = client_id
        self.client_secret = client_secret
        self.scopes = scopes
        self.expiry = expiry
        self.created_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    def to_dict(self):
        return {
            'tenantId': self.tenantId,
            'access_token': self.access_token,
            'refresh_token': self.refresh_token,
            'token_uri': self.token_uri,
            'client_id': self.client_id,
            'client_secret': self.client_secret,
            'scopes': self.scopes,
            'expiry': self.expiry,
            'created_at': self.created_at,
            'updated_at': self.updated_at
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            tenantId=data['tenantId'],
            access_token=data['access_token'],
            refresh_token=data['refresh_token'],
            token_uri=data['token_uri'],
            client_id=data['client_id'],
            client_secret=data['client_secret'],
            scopes=data['scopes'],
            expiry=data.get('expiry')
        ) 