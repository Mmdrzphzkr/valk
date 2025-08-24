from core.serializers import PamTypeInternalSerializer
from core.models import PamType
from accounts.models import User
from core.exceptions import PermissionError, NotFoundError, PamNotFoundError
from django.conf import settings
import logging
from django.db.models import Q

logger = logging.getLogger(__name__)

def generate_milvus_collection_name(name):
    name = name.replace(' ', '_').lower()
    name = name.replace('-', '_')
    
    return f'{name}_collection'

    
def generate_typesense_collection_name(name):
    name = name.replace(' ', '_').lower()
    name = name.replace('-', '_')
    return name


def get_pam_type_prompt_map(pam_type, only_active=True):
    try:
        if only_active:
            pam_type_obj = PamType.objects.get(slug=pam_type, active=True)
        else:
            pam_type_obj = PamType.objects.get(slug=pam_type)
    except PamType.DoesNotExist:
        raise ValueError(f'Pam type {pam_type} does not exist')
    
    return pam_type_obj.prompt_map


def get_pam_type_names(only_active=True):
    if only_active:
        return [pam_type.slug for pam_type in PamType.objects.filter(active=True)]
    return [pam_type.slug for pam_type in PamType.objects.all()]


def get_pam_types(only_active=True):
    if only_active:
        pam_types = PamType.objects.filter(active=True).order_by('id')
    else:
        pam_types = PamType.objects.all().order_by('id')
    serializer = PamTypeInternalSerializer(pam_types, many=True)
    return serializer.data


def get_pam_type_object(pam_type, only_active=True, user=None):
    filters = Q(slug=pam_type)
    if only_active:
        filters &= Q(active=True)
    
    try:
        return PamType.objects.filter(filters).distinct().first()
    except PamType.DoesNotExist:
        raise PamNotFoundError({'msg': f'Pam type {pam_type} is not found'})

def get_pam_types_dict():
    pam_types = PamType.objects.filter(active=True)
    return {pam_type.slug: pam_type for pam_type in pam_types}

def get_pam_type_object_without_filters(pam_type):
    try:
        return PamType.objects.get(slug=pam_type)
    except PamType.DoesNotExist:
        raise PamNotFoundError({'msg': f'Pam type {pam_type} is not found'})
