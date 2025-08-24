import logging
from django.conf import settings
import traceback
from django.core.files.storage import FileSystemStorage as DjangoFileSystemStorage

# storage = GoogleCloudStorage()
logger = logging.getLogger(__name__)

def replace_media_root_with_nginx_base_url(url):
    if not url:
        logger.error("URL is None", exc_info=True)
        return ''
    path = url.split(settings.MEDIA_ROOT)[1]
    return f'{settings.NGINX_BASE_URL}/media{path}'

def replace_media_root_with_base_url(url):
    from core.utils import get_base_url
    if not url:
        logger.error("URL is None", exc_info=True)
        return ''
    # Replace also for development environment
    path = url.split(settings.MEDIA_ROOT)[1]

    base_url = get_base_url()

    return f'{base_url}/media{path}'

class FileSystemStorage:
    def __init__(self):
        self.storage = DjangoFileSystemStorage()
        self.bucket_name = settings.GS_BUCKET_NAME

    def get_url_prefix(self):
        return settings.MEDIA_URL.rstrip('/')

    def upload_image(self, file, target_path):
        try:
            path = self.storage.save(target_path, file)
            return self.storage.url(path), True
        except Exception as e:
            logger.error(f"Error while uploading image to filesystem: {e}", exc_info=True)
            return "", False

    def delete_image(self, id, target_path):
        try:
            self.storage.delete(target_path)
            return True
        except Exception as e:
            logger.error(f"Error while deleting image from filesystem with id={id}: {e}", exc_info=True)
            return False

    def upload_file(self, file, target_path):
        try:
            path = self.storage.save(target_path, file)
            return self.storage.url(path), True
        except Exception as e:
            logger.error(f"Error while uploading file to filesystem: {e}", exc_info=True)
            return "", False

    def delete_file(self, target_path):
        try:
            self.storage.delete(target_path)
            return True
        except Exception as e:
            logger.error(f"Error while deleting file from filesystem: {e}", exc_info=True)
            return False
        
DATA_SOURCES_FILESYSTEM = FileSystemStorage()
