from core.models import PamType, Question, Settings
from django.core.signing import Signer, BadSignature
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter
from enum import Enum
from urllib.parse import urlparse
import re
from datetime import UTC, datetime, timedelta
import functools
import html
import logging
import os
import time
import traceback
import uuid
from django.db.models.functions import Lower
from django.conf import settings
import requests
from core import exceptions
import json
from io import BytesIO
from PIL import Image
from django.core.cache import caches
import hashlib
import pickle
from core.pam_types import get_pam_type_object, get_pam_type_prompt_map, get_pam_type_names
from slugify import slugify
import jwt
from core.gcp import DATA_SOURCES_FILESYSTEM
from core.requester import GeminiEmbedder

logger = logging.getLogger(__name__)

def create_pam_type_object(slug, name, intro_text, domain_knowledge, icon_url, stackoverflow_tag, stackoverflow_source, github_repo, maintainer=None):
    ogimage_url = ''
    active = True

    pam_type = PamType.objects.create(
        slug=slug,
        name=name,
        intro_text=intro_text,
        domain_knowledge=domain_knowledge,
        colors={"base_color": "#000", "light_color": "#fff"},
        icon_url=icon_url,
        ogimage_url=ogimage_url,
        stackoverflow_tag=stackoverflow_tag,
        stackoverflow_source=stackoverflow_source,
        github_repo=github_repo,
        active=active
    )
    if maintainer:
        pam_type.maintainers.add(maintainer)
    return pam_type

def validate_pam_type(pam_type, only_active=True):
    if pam_type not in get_pam_type_names(only_active=only_active):
        raise exceptions.PamNotFoundError({'msg': f'Pam type {pam_type} is not found.'})
    
def validate_image(image):
    if not image:
        return 'No image provided', None
    split = image.name.rsplit('.', 1)
    if len(split) != 2 or split[1] not in ['jpg', 'png', 'jpeg', 'svg']:
        return 'Invalid image extension', None
    return None, split

def clean_data_source_urls(urls):
    cleaned_urls = []
    for u in urls:
        # remove carriage return `\r` and newline `\n`
        url = u.replace('\r', '').replace('\n', '').strip()
        cleaned_urls.append(url)
    return cleaned_urls

def create_custom_pam_type_slug(name):
    # Custom replacements for special cases
    custom_replacements = [
        ('+', 'plus'),
        ('#', 'sharp'),
        ('&', 'and'),
        ('@', 'at'),
        ('|', 'or'),
        ('%', 'percent'),
        ('*', 'star'),
    ]
    # Convert to lowercase
    name = name.lower()

    # Apply custom replacements
    for old, new in custom_replacements:
        name = name.replace(old, new)

    # Use slugify with custom settings
    slug = slugify(name, 
                   replacements=custom_replacements,
                   allow_unicode=False,
                   lowercase=True,
                   separator='-')

    return slug

def upload_image_to_storage(image, name_without_extension, extension):
    from io import BytesIO

    # Open and process image
    img = Image.open(image)
    
    # Create 100x100 white background
    background = Image.new('RGBA', (100, 100), (255, 255, 255, 255))
    
    # Calculate resize dimensions while maintaining aspect ratio
    ratio = min(100 / img.width, 100 / img.height)
    new_size = (int(img.width * ratio), int(img.height * ratio))
    img = img.resize(new_size, Image.Resampling.LANCZOS)
    
    # Calculate position to center image
    pos = ((100 - new_size[0]) // 2, (100 - new_size[1]) // 2)
    
    # Paste resized image onto white background
    background.paste(img, pos, img if img.mode == 'RGBA' else None)
    
    # Convert to bytes
    img_byte_arr = BytesIO()
    background.save(img_byte_arr, format='PNG')
    img_byte_arr.seek(0)

    random_key = uuid.uuid4().hex[:30]
    expected_path = f'{settings.ENV}/pam_type_images/{name_without_extension}-{random_key}.png'

    path, success = DATA_SOURCES_FILESYSTEM.upload_file(img_byte_arr, expected_path)

    if not success:
        return 'Error uploading image', None
    
    return None, os.path.join(settings.MEDIA_ROOT, expected_path)


def with_redis_lock(redis_client, lock_key_func, timeout):
    class Locked(Exception):
        pass

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            logger.debug(f'Args: {args}. Kwargs: {kwargs}')
            try:
                # Handle both pam_type_slug and is_github parameters
                is_github = kwargs.get('is_github')
                if 'pam_type_slug' in kwargs:
                    if is_github is not None:
                        lock_key = lock_key_func(kwargs['pam_type_slug'], is_github)
                    else:
                        lock_key = lock_key_func(kwargs['pam_type_slug'])
                elif 'pam_type' in kwargs:
                    if is_github is not None:
                        lock_key = lock_key_func(kwargs['pam_type'].slug, is_github)
                    else:
                        lock_key = lock_key_func(kwargs['pam_type'].slug)
                elif type(lock_key_func) == str:
                    lock_key = lock_key_func
                else:
                    raise ValueError("Missing required pam_type_slug or pam_type parameter")
                
            except Exception as e:
                logger.error(f"Error generating lock key: {str(e)}", exc_info=True)
                raise e
                
            try:
                pipe = redis_client.pipeline()
                pipe.watch(lock_key)
                locked = pipe.get(lock_key)
                if locked == 'true':
                    raise Locked()
                pipe.multi()
                pipe.set(lock_key, 'true', ex=timeout)
                pipe.execute()

                try:
                    start_time = datetime.now(UTC)
                    result = func(*args, **kwargs)
                except Exception as e2:
                    raise e2
                finally:
                    if datetime.now(UTC) - start_time > timedelta(seconds=timeout):
                        logging.warn(f'The function {func.__name__} took longer than {timeout} seconds to execute.')
                    else:
                        redis_client.delete(lock_key)
                    
                return result

            except Locked:
                logging.warn(f'Could not acquire lock {lock_key}.')
                
            except Exception as e:
                logging.error(f'Failed to execute the function {func.__name__} due to {traceback.format_exc()}.')
                
        return wrapper
    return decorator

def get_default_settings():
    try:
        settings, created = Settings.objects.get_or_create(id=1)
    except Exception as exc:
        logger.error(f'Error getting default settings: {exc}', exc_info=True)
        raise exc
    return settings

# check given jwt's validity, it checks expiry, issuer and audience automatically
# of course jwt must be signed with corresponding private key, that's the whole point.
def decode_jwt(encoded_jwt):
    try:
        jwt.decode(
            encoded_jwt,
            settings.SECRET_KEY,
            issuer="pam-backend",
            audience=["nextjs-client"],
            algorithms=["HS256"]
        )
        return True
    except Exception as e:
        return False

def get_embedder_and_model():
    return (GeminiEmbedder(), "embedding-001")

def embed_texts(texts):
    return embed_texts_with_model(texts)

def embed_texts_with_model(texts, batch_size=32):
    """
    Embeds texts using the specified model choice
    """
    embedder, model_name = get_embedder_and_model()
    embeddings = []
    
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i+batch_size]
        embeddings.extend(embedder.embed_texts(batch))
    
    return embeddings

def split_text(text, max_length, min_length, overlap, separators=None):
    def merge_small_chunks(chunks, min_size=1000):
        merged_chunks = []
        current_chunk = ""

        for chunk in chunks:
            current_chunk += chunk
            if len(current_chunk) >= min_size:
                merged_chunks.append(current_chunk)
                current_chunk = ""
        
        if current_chunk:  # Add any remaining content
            if merged_chunks:
                merged_chunks[-1] += current_chunk  # Append to the last chunk if it exists
            else:
                merged_chunks.append(current_chunk)  # Create a new chunk if it's the only content

        return merged_chunks
    
    if separators is None:
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=max_length,
            chunk_overlap=overlap,
        )
    else:
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=max_length,
            chunk_overlap=overlap,
            separators=separators
        )

    chunks = splitter.split_text(text)
    merged_chunks = merge_small_chunks(chunks, min_length)

    return merged_chunks

def validate_slug(input_string):
    # Convert to lowercase
    input_string = input_string.lower()
    
    # Replace any non-alphanumeric character with a hyphen
    transformed = re.sub(r'[^a-z0-9\s-]', '-', input_string)
    
    # Replace spaces with hyphens
    transformed = transformed.replace(' ', '-')
    
    # Replace multiple hyphens in a row with a single hyphen
    transformed = re.sub(r'-+', '-', transformed)
    
    # Remove leading and trailing hyphens
    transformed = transformed.strip('-')

    return transformed

def get_base_url():
    """
    Returns the base URL for the current environment
    """
    default_settings = get_default_settings()

    return default_settings.pamaro_url.rstrip('/')
    
def generate_jwt():
    encoded = jwt.encode(
        {
            "iss": "pam-backend",
            "aud": "nextjs-client",
            "exp": datetime.utcnow() + timedelta(seconds=settings.JWT_EXPIRATION_SECONDS)
        },
        settings.SECRET_KEY,
        algorithm="HS256"
    )
    return encoded