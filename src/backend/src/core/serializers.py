from rest_framework import serializers
from core.models import WidgetId, DataSource, PamType, Question, FeaturedDataSource, APIKey, Settings
from core.gcp import replace_media_root_with_nginx_base_url
from django.conf import settings

class QuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Question
        fields = '__all__'


class QuestionCopySerializer(serializers.ModelSerializer):
    class Meta:
        model = Question
        exclude = ['id', 'similar_questions']
        
    def to_representation(self, instance):
        repr = super().to_representation(instance)
        repr['pam_type'] = instance.pam_type.name
        return repr
        
    def create(self, validated_data):
        pam_type_obj = PamType.objects.get(slug=validated_data.pop('pam_type'), active=True)
        validated_data['pam_type'] = pam_type_obj
        return Question.objects.create(**validated_data)


class FeaturedDataSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeaturedDataSource
        fields = '__all__'

        
class PamTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = PamType
        exclude = ['date_created', 'date_updated', 'id', 'milvus_collection_name', 'typesense_collection_name']

    def to_representation(self, instance):
        instance.icon_url = replace_media_root_with_nginx_base_url(instance.icon_url)
        repr = super().to_representation(instance)
        repr['ready'] = instance.ready
        return repr

        
class PamTypeInternalSerializer(serializers.ModelSerializer):
    class Meta:
        model = PamType
        fields = ['slug', 'name']

    def to_representation(self, instance):
        if not instance.name:
            instance.name = instance.slug
            instance.save()
            
        repr = super().to_representation(instance)
        
        return repr
    
class WidgetIdSerializer(serializers.ModelSerializer):
    class Meta:
        model = WidgetId
        fields = ['key', 'domain_url']



class DataSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataSource
        exclude = ['file', 'doc_ids', 'content', 'pam_type']

    def to_representation(self, instance):
        from core.utils import format_github_repo_error
        repr = super().to_representation(instance)
        if instance.type in [DataSource.Type.PDF, DataSource.Type.EXCEL]:
            del repr['url']
            repr['size'] = instance.file.size

        if instance.user_error:
            repr['error'] = instance.user_error

        if instance.type == DataSource.Type.GITHUB_REPO:
            if instance.error:
                repr['error'] = format_github_repo_error(instance.error, instance.user_error)

        return repr

class DataSourceAPISerializer(serializers.ModelSerializer):
    class Meta:
        model = DataSource
        fields = ['id', 'type', 'url', 'title', 'status', 'error', 'date_created', 'private', 'last_reindex_date', 'reindex_count']

    def to_representation(self, instance):
        from core.utils import format_github_repo_error
        repr = super().to_representation(instance)
        if instance.type in [DataSource.Type.PDF, DataSource.Type.EXCEL]:
            del repr['url']

        if instance.user_error:
            repr['error'] = instance.user_error

        if instance.type == DataSource.Type.GITHUB_REPO:
            if instance.error:
                repr['error'] = format_github_repo_error(instance.error, instance.user_error)

        return repr

class APIKeySerializer(serializers.ModelSerializer):
    class Meta:
        model = APIKey
        fields = ['id', 'key', 'name', 'date_created']