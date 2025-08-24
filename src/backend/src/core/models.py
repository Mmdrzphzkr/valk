import secrets
import traceback
import logging
import os
import uuid
from django.conf import settings
from django.db import models
from django.db.models import Index
from datetime import datetime
from django.core.exceptions import ValidationError
from urllib.parse import urlparse
from django.core.validators import URLValidator

from accounts.models import User

logger = logging.getLogger(__name__)

def get_datasource_upload_path(instance, filename):
    """
    Generate dynamic upload path for DataSource files.
    Path format: data_sources/<pam_type_slug>/<filename>
    """
    pam_type_slug = instance.pam_type.slug.lower()
    return f'data_sources/{pam_type_slug}/{filename}'

class Language(models.Model):
    code = models.CharField(max_length=10, unique=True)  # e.g., "ENGLISH"
    name = models.CharField(max_length=50)  # e.g., "English"
    iso_code = models.CharField(max_length=2, unique=True)  # e.g., "en"
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} ({self.code})"

    def get_iso_code(self):
        """Returns the ISO language code"""
        return self.iso_code

    class Meta:
        ordering = ['name']

def get_default_language():
    return Language.objects.get_or_create(code='ENGLISH', defaults={
        'name': 'English',
        'iso_code': 'en'
    })[0].id

class PamType(models.Model):
    slug = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=50, blank=True, null=True)
    maintainers = models.ManyToManyField(User, blank=True, related_name='maintained_pam_types')
    active = models.BooleanField(default=False)
    intro_text = models.TextField(default='', blank=True, null=True)
    custom = models.BooleanField(default=True)
    milvus_collection_name = models.CharField(max_length=100, blank=True, null=True)
    domain_knowledge = models.TextField(default='', blank=True, null=True)
    has_sitemap_added_questions = models.BooleanField(default=False)
    # GitHub repository limits
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    language = models.ForeignKey(Language, on_delete=models.SET_DEFAULT, default=get_default_language)

    def get_language_code(self):
        """Returns the ISO language code for the selected language"""
        return self.language.get_iso_code() if self.language else 'en'

    def __str__(self):
        return self.slug

    def generate_widget_id(self, domain_url):
        """
        Generates a new widget ID for this pam type and domain.
        If an active key exists for the domain, raises ValidationError.
        Validates that the domain URL is properly formatted.
        """
        if domain_url:
            # Normalize domain_url
            domain_url = domain_url.rstrip('/')

            # Validate URL format
            url_validator = URLValidator()
            try:
                url_validator(domain_url)
            except ValidationError:
                raise ValidationError({'msg': 'Invalid URL format'})

            # Additional domain validation
            parsed_url = urlparse(domain_url)
            if not parsed_url.netloc:
                raise ValidationError({'msg': 'Invalid domain URL'})

            # Ensure URL has valid scheme
            if parsed_url.scheme not in ['http', 'https']:
                raise ValidationError({'msg': 'URL must start with http:// or https://'})

        # Check for existing widget for this domain/pam type combination
        existing_key = WidgetId.objects.filter(
            pam_type=self,
            domain_url=domain_url,
        ).first()

        if existing_key:
            raise ValidationError({'msg': 'This domain url already has a widget ID'})

        # Generate new key
        key = secrets.token_urlsafe(32)
        WidgetId.objects.create(
            pam_type=self,
            key=key,
            domain_url=domain_url
        )
        return key

    @property
    def prompt_map(self):
        return {
            "pam_type": self.name,
            "domain_knowledge": self.domain_knowledge,
            "language": self.language
        }
    
    @property
    def text_embedding_model(self):
        return "GEMINI_EMBEDDING_001"

    @property
    def ready(self):
        # Check if all its data sources are processed
        non_processed_count = DataSource.objects.filter(pam_type=self, status=DataSource.Status.NOT_PROCESSED).count()
        non_written_count = DataSource.objects.filter(
            pam_type=self, status=DataSource.Status.SUCCESS, in_milvus=False).count()

        return non_processed_count == 0 and non_written_count == 0

    def save(self, *args, **kwargs):
        from core.utils import validate_slug
        from core.pam_types import generate_milvus_collection_name, generate_typesense_collection_name
        if 'domain_knowledge' not in self.prompt_map:
            raise ValidationError({'msg': 'Domain knowledge field is required'})

        domain_knowledge = self.prompt_map['domain_knowledge']
        if len(domain_knowledge) > 200:
            raise ValidationError({'msg': f'Domain knowledge must be 200 characters or less. Got: {domain_knowledge}'})

        if not self.id:  # If it is a new object
            if not self.slug:
                self.slug = validate_slug(self.name)

            self.milvus_collection_name = generate_milvus_collection_name(self.slug)
            self.typesense_collection_name = generate_typesense_collection_name(self.slug)

        if ' ' in self.slug:
            raise ValidationError({'msg': 'Pam type name must not contain spaces'})

        if self.slug == '':
            raise ValidationError({'msg': 'Pam type name cannot be empty'})

        super().save(*args, **kwargs)

class DataSource(models.Model):
    class Type(models.TextChoices):
        PDF = "PDF"
        YOUTUBE = "YOUTUBE"

    class Status(models.TextChoices):
        NOT_PROCESSED = "NOT_PROCESSED"
        SUCCESS = "SUCCESS"
        FAIL = "FAIL"

    type = models.CharField(
        max_length=50,
        choices=[(tag.value, tag.value) for tag in Type],
        default=Type.PDF.value,
    )
    url = models.URLField(max_length=2000, null=True, blank=True)  # If website or youtube
    pam_type = models.ForeignKey(
        PamType, on_delete=models.CASCADE, null=True, blank=True
    )
    title = models.TextField(null=True, blank=True)
    file = models.FileField(
        upload_to=get_datasource_upload_path,
        blank=True,
        null=True
    )
    content = models.TextField(null=True, blank=True)
    in_milvus = models.BooleanField(default=False)
    doc_ids = models.JSONField(
        default=list, blank=True, null=True
    )  # If written to milvus
    status = models.CharField(
        max_length=50,
        choices=[(tag.value, tag.value) for tag in Status],
        default=Status.NOT_PROCESSED.value,
    )
    error = models.TextField(default='', blank=True, null=False)
    content_rewritten = models.BooleanField(default=False)
    original_content = models.TextField(null=True, blank=True)

    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)
    initial_summarizations_created = models.BooleanField(default=False)
    final_summarization_created = models.BooleanField(default=False)

    default_branch = models.CharField(max_length=100, null=True, blank=True)  # Only used for Github Repos

    private = models.BooleanField(default=False)

    last_reindex_date = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    reindex_count = models.IntegerField(default=0)

    scrape_tool = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        unique_together = ["url", "pam_type"]

    def __str__(self):
        return f"{self.id} - {self.title}"

    def get_file_path(self):
        # Only used once while writing, after that, it is written to url
        pam_type = self.pam_type.slug.lower()
        file_name = os.path.basename(self.file.name)
        name, ext = os.path.splitext(file_name)
        random_key = uuid.uuid4().hex[:30]
        if self.pam_type.custom:
            return f'./{settings.ENV}/custom_pams/{pam_type}/{name}-{random_key}{ext}'
        return f'./{settings.ENV}/default_pams/{pam_type}/{name}-{random_key}{ext}'

    def get_file_path_local(self):
        return os.path.join(settings.MEDIA_ROOT, 'data_sources', self.pam_type.slug, self.file.name)

    def get_url_prefix(self):
        return f'https://storage.googleapis.com/{settings.GS_DATA_SOURCES_BUCKET_NAME}'

    def get_metadata(self):
        if self.type == DataSource.Type.PDF:
            return {
                'title': self.title,
            }
        return {
            'link': self.url,
            'title': self.title,
        }

    def save(self, *args, **kwargs):
        # If it is already created
        if self.id:
            super().save(*args, **kwargs)
            return

        # Check for existence. Return if it exists
        if self.type == DataSource.Type.PDF:
            self.title = self.file.name.split('/')[-1]
            existing_data_source = DataSource.objects.filter(
                type=self.type,
                pam_type=self.pam_type,
                title=self.title).first()
        else:
            existing_data_source = DataSource.objects.filter(
                type=self.type,
                pam_type=self.pam_type,
                url=self.url).first()

        if existing_data_source:
            raise DataSourceExists({'id': existing_data_source.id, 'title': existing_data_source.title})

        if self.type == DataSource.Type.PDF:
            if self.file:
                self.url = self.get_file_path_local()
            else:
                raise Exception("File is required")
        else:
            # Check if url format is valid
            if not self.url.startswith(('http://', 'https://')):
                raise Exception("Invalid URL format")


        super().save(*args, **kwargs)


    def write_to_milvus(self):
        from core.utils import embed_texts, split_text
        from core.milvus_utils import insert_vectors

        if self.in_milvus:
            return
        
        splitted = split_text(
            self.content,
            settings.SPLIT_SIZE,
            settings.SPLIT_MIN_LENGTH,
            settings.SPLIT_OVERLAP,
            separators=["\n\n", "\n", ".", "?", "!", " ", ""]
        )

        type = self.type
        link = self.url
        title = self.title

        # 1- Embed the texts
        try:
            embeddings = embed_texts(splitted)
        except Exception as e:
            logger.error(f"Error embedding texts: {traceback.format_exc()}")
            self.status = DataSource.Status.FAIL
            self.save()
            raise e

        if embeddings is None:
            logger.error(f"Embeddings is None. {traceback.format_exc()}")
            raise Exception("Embeddings is None")

        # 2- Prepare the metadata
        docs = []
        split_num = 0
        for i, split in enumerate(splitted):
            split_num += 1
            docs.append(
                {
                    "metadata": {
                        "type": type,
                        "link": link,
                        "split_num": split_num,
                        "title": title,
                    },
                    "text": split,
                    "vector": embeddings[i],
                }
            )

        # 3- Write to milvus
        collection_name = self.pam_type.milvus_collection_name
        ids = insert_vectors(collection_name, docs, dimension=768)
        # 4- Update the model
        if self.doc_ids is None:
            self.doc_ids = []
        self.doc_ids += ids

        self.in_milvus = True
        self.status = DataSource.Status.SUCCESS
        self.save()

    def delete_from_milvus(self, overridden_model=None):
        from core.milvus_utils import delete_vectors

        if not self.in_milvus:
            return

        ids = self.doc_ids
        collection_name = self.pam_type.milvus_collection_name
        delete_vectors(collection_name, ids)

        self.doc_ids = []
        self.in_milvus = False

        self.save()

class Settings(models.Model):
    rerank_threshold = models.FloatField(default=0.01)
    rerank_threshold_llm_eval = models.FloatField(default=0.01)
    trust_score_threshold = models.FloatField(default=0.0)
    pricings = models.JSONField(default=dict)
    widget_answer_max_length = models.IntegerField(default=150)
    openai_api_key = models.CharField(max_length=500, null=True, blank=True)
    is_openai_key_valid = models.BooleanField(default=False)
    firecrawl_api_key = models.CharField(max_length=500, null=True, blank=True)
    is_firecrawl_key_valid = models.BooleanField(default=False)
    youtube_api_key = models.CharField(max_length=500, null=True, blank=True)
    is_youtube_key_valid = models.BooleanField(default=False)
    embedding_model_configs = models.JSONField(default=dict, blank=True, null=True)
    ollama_url = models.URLField(max_length=2000, null=True, blank=True)
    is_ollama_url_valid = models.BooleanField(default=False)
    ollama_embedding_model = models.CharField(max_length=100, null=True, blank=True)
    ollama_embedding_model_dimension = models.IntegerField(default=0)
    last_valid_embedding_model = models.CharField(max_length=100, null=True, blank=True)
    last_valid_embedding_model_dimension = models.IntegerField(default=0)
    is_ollama_embedding_model_valid = models.BooleanField(default=False)
    ollama_base_model = models.CharField(max_length=100, null=True, blank=True)
    is_ollama_base_model_valid = models.BooleanField(default=False)
    pamaro_url = models.TextField(null=True, blank=True, default='http://localhost:8029')

    code_file_extensions = models.JSONField(default=list, blank=True, null=True)  # Used for github repos
    package_manifest_files = models.JSONField(default=list, blank=True, null=True)  # Used for github repos

    # Splitting configuration
    split_size = models.IntegerField(default=2000)
    split_overlap = models.IntegerField(default=300)
    split_min_length = models.IntegerField(default=500)

    def save(self, *args, **kwargs):
        if self.ollama_base_model and ':' not in self.ollama_base_model:
            self.ollama_base_model = f'{self.ollama_base_model}:latest'

        if self.ollama_embedding_model and ':' not in self.ollama_embedding_model:
            self.ollama_embedding_model = f'{self.ollama_embedding_model}:latest'

        super().save(*args, **kwargs)

    def __str__(self):
        return f"Settings ID: {self.id}"
    
class WidgetId(models.Model):
    pam_type = models.ForeignKey(PamType, on_delete=models.CASCADE, related_name='widget_ids')
    key = models.CharField(max_length=100, unique=True)
    domain_url = models.URLField(max_length=2000)
    domain = models.URLField(max_length=2000)  # New field to store the base domain
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Widget ID'
        verbose_name_plural = 'Widget IDs'
        unique_together = ['pam_type', 'domain_url']

    def __str__(self):
        return f"{self.pam_type.slug} - {self.domain_url}"

    def clean(self):
        if self.domain_url:
            # Remove trailing slashes and normalize domain
            self.domain_url = self.domain_url.rstrip('/')
            # Extract and store the domain
            parsed_url = urlparse(self.domain_url)
            self.domain = f"{parsed_url.scheme}://{parsed_url.netloc}"

        # Ensure domain is unique per pam type if specified
        if self.domain_url and WidgetId.objects.filter(
            pam_type=self.pam_type,
            domain_url=self.domain_url,
        ).exclude(id=self.id).exists():
            raise ValidationError('This domain is already registered for this pam type')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    @classmethod
    def validate_key(cls, widget_id):
        """
        Validates if a widget ID exists
        Returns the WidgetId object if valid, None otherwise.
        """
        try:
            return cls.objects.get(key=widget_id)
        except cls.DoesNotExist:
            return None
        
class DataSourceExists(Exception):
    pass

class Question(models.Model):
    slug = models.SlugField(max_length=1500)
    question = models.TextField()
    old_question = models.TextField(default='', blank=True, null=True)  # For tracking changes
    user_question = models.TextField(default='', blank=True, null=True)
    og_image_url = models.URLField(max_length=2000, default='', blank=True, null=True)
    content = models.TextField()
    description = models.TextField()
    change_count = models.IntegerField(default=0)
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    context_distances = models.JSONField(default=list, blank=True, null=False)

    pam_type = models.ForeignKey(
        "PamType", on_delete=models.SET_NULL, null=True, blank=True
    )

    references = models.JSONField(default=dict, blank=True, null=True)
    prompt = models.TextField(default="", blank=True, null=True)

    english = models.BooleanField(default=True)
    parent = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="parent_question")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    times = models.JSONField(default=dict, blank=True, null=False)
    enhanced_question = models.TextField(default='', blank=True, null=True)

    def __str__(self):
        return f"{self.id} - {self.slug}"

    def save(self, *args, **kwargs):
        existing_by_slug = Question.objects.filter(
            slug=self.slug,
            pam_type=self.pam_type,
        ).exclude(pk=self.pk).exists()

        if existing_by_slug:
            raise ValidationError("A question with this slug and pam type already exists")

        if not self.user_question:
            self.user_question = self.question

        super().save(*args, **kwargs)

class APIKey(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    key = models.CharField(max_length=100, unique=True)
    integration = models.BooleanField(default=False)
    name = models.CharField(max_length=100, null=True, blank=True)
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    @classmethod
    def validate_key(cls, api_key):
        try:
            return cls.objects.get(key=api_key)
        except cls.DoesNotExist:
            return None

class FeaturedDataSource(models.Model):
    pam_type = models.ForeignKey(PamType, on_delete=models.CASCADE)
    type = models.CharField(max_length=50, choices=DataSource.Type.choices, default=DataSource.Type.PDF)
    title = models.TextField(null=False, blank=False)
    description = models.TextField(null=False, blank=False)
    icon_url = models.URLField(max_length=2000, null=False, blank=False)
    active = models.BooleanField(default=True)
    url = models.URLField(max_length=2000, null=True, blank=True)  # If website or youtube

    def __str__(self):
        return f"{self.title} - {self.type}"
