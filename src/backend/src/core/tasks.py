from datetime import datetime, UTC
import logging
import traceback
from celery import shared_task
import redis
import requests
from core.exceptions import YouTubeContentExtractionError
from core import milvus_utils
from core.data_sources import fetch_data_source_content
from core.pam_types import get_pam_type_names, get_pam_type_object, get_pam_type_object_without_filters
from core.models import DataSource, PamType, Settings, PamType
from core.utils import with_redis_lock, get_default_settings
from django.conf import settings
import time
import re
from django.db import transaction


logger = logging.getLogger(__name__)
redis_client = redis.Redis(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    db=0,
    charset="utf-8",
    decode_responses=True,
)

@shared_task
def data_source_retrieval(pam_type_slug=None, countdown=0):
    logger.info('Data source retrieval')

    @with_redis_lock(
        redis_client,
        lambda pam_type_slug: f'data_source_retrieval_lock_{pam_type_slug}_other',
        settings.DATA_SOURCE_RETRIEVAL_LOCK_DURATION_SECONDS,
    )
    def process_pam_type_data_sources(pam_type_slug):
        if countdown > 0:
            time.sleep(countdown)
        logger.info("here1")
        pam_type_object = get_pam_type_object_without_filters(pam_type_slug)
        
        data_sources = DataSource.objects.filter(
            status=DataSource.Status.NOT_PROCESSED,
            pam_type=pam_type_object
        )

        # Process other sources (and website sources if not using Firecrawl) individually
        language_code = pam_type_object.get_language_code()
        for data_source in data_sources:
            try:
                data_source = fetch_data_source_content(data_source, language_code)
                data_source.status = DataSource.Status.SUCCESS
            except YouTubeContentExtractionError as e:
                logger.warning(f"Error while fetching YouTube data source: {e}")
                data_source.status = DataSource.Status.FAIL
                data_source.error = str(e)
                data_source.user_error = str(e)
                data_source.save()
                continue
            except Exception as e:
                logger.error(f"Error while fetching data source: {traceback.format_exc()}")
                data_source.status = DataSource.Status.FAIL
                data_source.error = str(e)
                data_source.user_error = "Error while fetching data source"
                data_source.save()
                continue
            
            data_source.status = DataSource.Status.SUCCESS
            data_source.error = ''
            data_source.user_error = ''
            data_source.last_successful_index_date = datetime.now()
            data_source.save()
            try:
                data_source.write_to_milvus()
            except Exception as e:
                logger.error(f"Error while writing to milvus: {e}", exc_info=True)
                data_source.status = DataSource.Status.FAIL
                data_source.error = str(e)
                data_source.save()

    # Main func
    if pam_type_slug:
        process_pam_type_data_sources(pam_type_slug=pam_type_slug)
    else:
        pam_type_slugs = get_pam_type_names()
        for pam_type_slug in pam_type_slugs:
            # Process both GitHub and non-GitHub sources in parallel
            process_pam_type_data_sources(pam_type_slug=pam_type_slug)

    logger.info("Data source retrieval completed for all pam types")
