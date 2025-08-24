from asgiref.sync import sync_to_async
from rest_framework.test import APIRequestFactory
from slack_sdk.errors import SlackApiError
import json
import logging
import aiohttp
import random
import string
import time
from datetime import UTC, datetime, timedelta
from typing import Generator
import re
from accounts.models import User
from django.conf import settings
from django.core.cache import caches
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt
from core.requester import GeminiRequester
from core.models import FeaturedDataSource, Question, WidgetId, DataSource, PamType, APIKey, Settings
from core.handlers import APIResponseHandler
from accounts.models import User
from core.services.ask import api_ask
from core.utils import (
    # Authentication & validation
    validate_pam_type, validate_image, 
    
    clean_data_source_urls, create_custom_pam_type_slug,
    create_pam_type_object, upload_image_to_storage,
    
)
from core.tasks import data_source_retrieval
from core.pam_types import get_pam_type_object, get_pam_types
from core.exceptions import PermissionError, NotFoundError
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import api_view, parser_classes, throttle_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from core.auth import (
    api_key_auth,
    auth,
)
from core.data_sources import (
    PDFStrategy,
    YouTubeStrategy,
)
from core.exceptions import NotFoundError, PermissionError
from core.pam_types import (
    get_pam_type_object,
    get_pam_types,
)
from core.models import (
    DataSource,
    PamType,
    WidgetId,
)
from core.requester import GeminiRequester
from core.serializers import (
    APIKeySerializer,
    DataSourceAPISerializer,
    DataSourceSerializer,
    FeaturedDataSourceSerializer,
    PamTypeInternalSerializer,
    PamTypeSerializer,
    QuestionCopySerializer,
    WidgetIdSerializer,
)
from core.utils import (
    create_pam_type_object,
)

from core.pam_types import (
    get_pam_type_object,
    get_pam_types,
)

logger = logging.getLogger(__name__)

def create_pam_type(name, domain_knowledge, intro_text, stackoverflow_tag, stackoverflow_source, github_repo, image, maintainer=None):
    """Utility function to handle pam type creation logic"""
    if not name or len(name) < 2:
        raise ValueError('Pam type name must be at least 2 characters')
    if len(name) > 18:
        raise ValueError('Pam type name must not exceed 18 characters')

    error, split = validate_image(image)
    if error:
        raise ValueError(error)

    name_without_extension = split[0].replace(' ', '_')
    extension = split[1]

    error, icon_url = upload_image_to_storage(image, name_without_extension, extension)
    if error:
        raise ValueError(error)

    try:
        slug = create_custom_pam_type_slug(name)
    except Exception as e:
        logger.error(f'Error while slugifying the name: {e}', exc_info=True)
        raise ValueError(e.args[0])

    if len(slug) < 2:
        raise ValueError('Pam type name must be at least 2 characters')
    
    if PamType.objects.filter(slug=slug).exists():
        raise ValueError(f'Pam type {slug} already exists')

    try:
        pam_type_object = create_pam_type_object(
            slug, name, intro_text, domain_knowledge, icon_url, 
            stackoverflow_tag, stackoverflow_source, github_repo, maintainer
        )
    except Exception as e:
        logger.error(f'Error while creating pam type: {e}', exc_info=True)
        raise ValueError(e.args[0])
        
    return pam_type_object

@api_view(['POST'])
@auth
def create_pam_type_internal(request):
    data = request.data
    try:
        pam_type_object = create_pam_type(
            name=data.get('name'),
            domain_knowledge=data.get('domain_knowledge'),
            intro_text=data.get('intro_text'),
            stackoverflow_tag=data.get('stackoverflow_tag', ""),
            stackoverflow_source=data.get('stackoverflow_source', False),
            github_repo=data.get('github_repo', ""),
            image=request.FILES.get('icon_image'),
        )
        return Response(PamTypeSerializer(pam_type_object).data, status=status.HTTP_200_OK)
    except ValueError as e:
        return Response({'msg': str(e)}, status=status.HTTP_400_BAD_REQUEST)
    
@api_view(['GET'])
@auth
def get_pam_type_resources(request, pam_type):
    try:
        resources = []

        # Add featured data sources first
        featured_data_sources = FeaturedDataSource.objects.filter(pam_type__slug=pam_type, active=True)
        serializer = FeaturedDataSourceSerializer(featured_data_sources, many=True)
        
        for data_source in serializer.data:
            resources.append({
                "title": data_source['title'],
                "description": data_source['description'],
                "icon": data_source['icon_url'],
                "url": data_source['url']
            })

        response_data = {
            'pam_type': pam_type,
            'total_resources': len(resources),
            'resources': resources
        }

        return Response(response_data, status=status.HTTP_200_OK)

    except PamType.DoesNotExist:
        logger.warning(f'Pam type "{pam_type}" not found')
        return Response({'msg': f'Pam type "{pam_type}" not found'}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        logger.error(f'Error while getting pam type resources: {e}', exc_info=True)
        return Response({'msg': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
@parser_classes([MultiPartParser, FormParser])
def create_data_sources(request, pam_type):
    pam_type_object = get_pam_type_object(pam_type, only_active=False)

    pdf_files = request.FILES.getlist('pdf_files', [])
    youtube_urls = request.data.get('youtube_urls', '[]')
    website_urls = request.data.get('website_urls', '[]')
    github_urls = request.data.get('github_urls', '[]')
    pdf_privacies = request.data.get('pdf_privacies', '[]')
    
    try:
        youtube_urls = json.loads(youtube_urls)
        website_urls = json.loads(website_urls)
        github_urls = json.loads(github_urls)
        pdf_privacies = json.loads(pdf_privacies)
    except Exception as e:
        logger.error(f'Error while parsing urls: {e}', exc_info=True)
        return Response({'msg': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    if not pdf_files and not youtube_urls and not website_urls and not github_urls:
        return Response({'msg': 'No data sources provided'}, status=status.HTTP_400_BAD_REQUEST)

    results = []
    strategies = {
        'pdf': PDFStrategy(),
        'youtube': YouTubeStrategy(),
    }

    for i, pdf_file in enumerate(pdf_files):
        results.append(strategies['pdf'].create(pam_type_object, pdf_file, pdf_privacies[i]))

    youtube_urls = clean_data_source_urls(youtube_urls)
    for youtube_url in youtube_urls:
        results.append(strategies['youtube'].create(pam_type_object, youtube_url))

    website_urls = clean_data_source_urls(website_urls)
    for website_url in website_urls:
        results.append(strategies['website'].create(pam_type_object, website_url))

    github_urls = clean_data_source_urls(github_urls)
    for github_url in github_urls:
        results.append(strategies['github'].create(pam_type_object, github_url))
    
    data_source_retrieval.delay(pam_type_slug=pam_type_object.slug)

    return Response({
        'msg': 'Data sources processing completed',
        'results': results
    }, status=status.HTTP_200_OK)

@api_view(['POST'])
@auth
def data_sources(request, pam_type):
    validate_pam_type(pam_type, only_active=False)
    return create_data_sources(request, pam_type)

@api_view(['GET'])
@auth
def pam_types(request):
    # Default get all active pam types. If ?all=1, get all pam types.
    get_all = request.query_params.get('all', '0')
    if get_all == '1':
        return Response(get_pam_types(only_active=False), status=status.HTTP_200_OK)
    else:
        return Response(get_pam_types(only_active=True), status=status.HTTP_200_OK)

@api_view(['GET'])
@auth
def pam_type(request, slug):
    pam_type_object = get_pam_type_object(slug)
    serializer = PamTypeInternalSerializer(pam_type_object)
    return Response(serializer.data, status=status.HTTP_200_OK)

@api_view(['POST'])
@api_key_auth
def api_answer(request, pam_type):
    """
    API endpoint for answering questions.
    Supports both streaming and non-streaming responses.
    Creates a binge for root questions and supports follow-up questions within a binge.
    """
    # Initialize response handler
    response_handler = APIResponseHandler()
    
    # Get pam type
    pam_type_object = get_pam_type_object(pam_type, user=request.user)
    
    # Get request parameters
    question = request.data.get('question')
    stream = request.data.get('stream', False)
    fetch_existing = request.data.get('fetch_existing', False)
    user = request.user

    # Initialize with default values
    binge = None
    parent = None

    # Get API response
    api_response = api_ask(
        question=question,
        pam_type=pam_type_object,
        parent=parent,
        fetch_existing=fetch_existing,
        user=user,
    )
    
    # Handle error case
    if api_response.error:
        return response_handler.handle_error_response(api_response.error)
    
    # Handle streaming case
    return response_handler.handle_stream_response(api_response.content)
