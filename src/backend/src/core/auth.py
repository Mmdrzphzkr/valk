import logging
from django.conf import settings
from accounts.models import User
from rest_framework.response import Response
from rest_framework import status
from functools import wraps
from django.conf import settings
from rest_framework.response import Response
from rest_framework import status
from jwt import PyJWKClient
import jwt
from core.utils import decode_jwt
from core.models import APIKey, WidgetId
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

def auth(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        auth_token = request.headers.get('Authorization')
        if auth_token is None or auth_token != settings.AUTH_TOKEN:
            return Response({'msg': "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)
        return view_func(request, *args, **kwargs)
    return wrapper


def api_key_auth(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        api_key = request.headers.get('X-API-KEY')
        if not api_key:
            return Response({'msg': 'API key is required'}, status=status.HTTP_401_UNAUTHORIZED)
        
        api_key_obj = APIKey.validate_key(api_key)
        if not api_key_obj:
            return Response({'msg': 'Invalid API key'}, status=status.HTTP_401_UNAUTHORIZED)
        
        request.user = api_key_obj.user
        request.auth0_id = api_key_obj.user.auth0_id
        
        request.api_type = 'API'
            
        return view_func(request, *args, **kwargs)
    return wrapper
