import logging
import os
from django.dispatch import receiver
from core.models import DataSource, PamType
from django.db.models.signals import pre_delete, post_delete, post_save, pre_save
from core import milvus_utils

logger = logging.getLogger(__name__)

@receiver(post_save, sender=DataSource)
def data_source_retrieval_on_creation(sender, instance: DataSource, created, **kwargs):
    from core.tasks import data_source_retrieval

    if created and instance.status == DataSource.Status.NOT_PROCESSED:
        print("here")
        data_source_retrieval.delay(pam_type_slug=instance.pam_type.slug, countdown=1)


@receiver(pre_delete, sender=DataSource)
def clear_data_source(sender, instance: DataSource, **kwargs):
    logger.info(f"Clearing data source: {instance.id}")
    if instance.type in [DataSource.Type.PDF] and instance.url:
        try:
            os.remove(instance.url)
        except Exception as e:
            logger.error(f"Error deleting local file: {e}", exc_info=True)

    if instance.in_milvus:
        instance.delete_from_milvus()


@receiver(post_save, sender=PamType)
def create_milvus_collection(sender, instance: PamType, created, **kwargs):
    collection_name = instance.milvus_collection_name
    if created and not milvus_utils.collection_exists(collection_name=collection_name):
        milvus_utils.create_context_collection(collection_name, dimension=768)


@receiver(pre_delete, sender=PamType)
def delete_milvus_collection_on_pam_delete(sender, instance: PamType, **kwargs):
    collection_name = instance.milvus_collection_name
    if milvus_utils.collection_exists(collection_name=collection_name):
        try:
            milvus_utils.drop_collection(collection_name)
            logger.info(f"Successfully deleted Milvus collection: {collection_name}")
        except Exception as e:
            logger.error(f"Error deleting Milvus collection {collection_name}: {e}", exc_info=True)
    else:
        logger.warning(f"Milvus collection {collection_name} does not exist, skipping deletion.")