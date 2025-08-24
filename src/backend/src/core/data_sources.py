import logging
import re
import traceback
from langchain_community.document_loaders import YoutubeLoader, PyPDFLoader
from abc import ABC, abstractmethod
from core.exceptions import PDFContentExtractionError, YouTubeContentExtractionError
from core.models import DataSource, DataSourceExists
from core.gcp import replace_media_root_with_nginx_base_url, replace_media_root_with_base_url
import unicodedata
from youtube_transcript_api import YouTubeTranscriptApi, TranscriptsDisabled, NoTranscriptFound, VideoUnavailable

logger = logging.getLogger(__name__)


def youtube_content_extraction(youtube_url, language_code='en'):
    transctipt_langs = ["en", 'hi', 'es', 'zh-Hans', 'zh-Hant', 'ar']
    if language_code not in transctipt_langs:
        transctipt_langs.append(language_code)

    video_id = youtube_url.split("v=")[-1].split("&")[0]
    print(video_id)

    try:
        transcript = YouTubeTranscriptApi.list_transcripts(video_id)

        # Try to get transcript in desired or fallback language
        for lang in transctipt_langs:
            try:
                if lang != transcript.find_transcript([lang]).language_code:
                    content = transcript.find_transcript([lang]).translate(lang).fetch()
                else:
                    content = transcript.find_transcript([lang]).fetch()
                break
            except Exception:
                traceback.print_exc()
                continue
        else:
            logger.error(f"No transcript found for YouTube URL {youtube_url}")
            raise YouTubeContentExtractionError("No transcript found for the YouTube URL")

    except (VideoUnavailable, NoTranscriptFound, TranscriptsDisabled):
        logger.error(f"No transcript available: {traceback.format_exc()}")
        raise YouTubeContentExtractionError("Transcript not available for this video")
    except Exception as e:
        logger.error(f"Error extracting transcript: {traceback.format_exc()}")
        raise YouTubeContentExtractionError("Error extracting content from the YouTube URL")

    # Stitch transcript together
    raw_text = " ".join([item.text for item in content])

    # Clean it up
    clean_text = re.sub(r'\[[^\]]*\]', '', raw_text).strip()

    document_dict = {
        "metadata": {"video_id": video_id},
        "content": clean_text,
    }

    return document_dict


def pdf_content_extraction(pdf_path):
    try:
        pdf_path = replace_media_root_with_nginx_base_url(pdf_path)
        loader = PyPDFLoader(pdf_path)
        pages = loader.load()
    except Exception as e:
        logger.error(f"Error extracting content from PDF {pdf_path}: {traceback.format_exc()}")
        try:
            error_message = e.args[0]
            if pdf_path in error_message:
                # Replace the actual path with a placeholder
                error_message = error_message.replace(pdf_path, 'pdf_path')
        except Exception as e:
            error_message = 'Unknown error'
        raise PDFContentExtractionError(error_message)
    
    content = '\n'.join([page.page_content for page in pages])
    sanitized_content = content.replace('\x00', '')
    return sanitized_content


def clean_title(title):
    title = title.replace('Copy to clipboard', '').strip()
    title = title.split('ContentsMenuExpandLight')[0].strip()
    title = title.split(' - This feature is available in the latest Canary')[0].strip()
    title = title.split('TwitterFacebookInstagramLinkedInYouTube')[0].strip()   # https://www.ycombinator.com/people
    # Remove repeated sequences of two or more characters
    title = re.sub(r'(.{2,})\1+', r'\1', title)
    return title.strip()


def clean_content(content):
    # Remove image references with any URL (data:, http:, https:, etc)
    content = re.sub(r'!\[[^\]]*\]\([^)]+\)', '', content)
    
    # Remove non-ascii characters
    # content = re.sub(r'[^\x00-\x7F]+', '', content)

    # Remove the line starting with: Copy to clipboard
    content = re.sub(r'\nCopy to clipboard\n', '', content)

    # Remove repeated phrases like lines of equal signs or dashes
    content = re.sub(r'={10,}|-{10,}', '', content)

    # Remove the line starting with: You signed in with another tab or window.
    content = re.sub(r'^You signed in with another tab or window.*$\n?', '', content, flags=re.MULTILINE)

    # Remove the line starting with: {{ message }}
    content = re.sub(r'^{{ message }}.*$\n?', '', content, flags=re.MULTILINE)

    # Remove the line starting with: You cant perform that action at this time.
    content = re.sub(r'^You cant perform that action at this time.*$\n?', '', content, flags=re.MULTILINE)
    return content.strip()


def sanitize_filename(filename):
    normalized = unicodedata.normalize('NFKD', filename)
    ascii_filename = normalized.encode('ASCII', 'ignore').decode('ASCII')
    clean_filename = re.sub(r'[^\w\-\.]', '_', ascii_filename)
    return clean_filename

def fetch_data_source_content(data_source, language_code):
    from core.models import DataSource

    if data_source.type == DataSource.Type.PDF:
        data_source.content = pdf_content_extraction(data_source.url)
        data_source.scrape_tool = 'pdf'
    elif data_source.type == DataSource.Type.YOUTUBE:
        content = youtube_content_extraction(data_source.url, language_code)
        content['metadata']['title'] = data_source.title
        data_source.content = content['content']
        data_source.scrape_tool = 'youtube'

    data_source.error = ""
    return data_source

class DataSourceStrategy(ABC):
    @abstractmethod
    def create(self, pam_type_object, data):
        pass


class PDFStrategy(DataSourceStrategy):
    def create(self, pam_type_object, pdf_file, private=False):
        try:
            pdf_file.name = sanitize_filename(pdf_file.name)
            
            data_source = DataSource.objects.create(
                type=DataSource.Type.PDF,
                pam_type=pam_type_object,
                file=pdf_file,
                private=private
            )
            return {
                'type': 'PDF',
                'file': pdf_file.name,
                'status': 'success',
                'id': data_source.id,
                'title': data_source.title
            }
        except DataSourceExists as e:
            return {
                'type': 'PDF',
                'file': pdf_file.name,
                'status': 'exists',
                'id': e.args[0]['id'],
                'title': e.args[0]['title']
            }
        except Exception as e:
            logger.error(f'Error processing PDF {pdf_file.name}: {traceback.format_exc()}')
            return {
                'type': 'PDF',
                'file': pdf_file.name,
                'status': 'error',
                'message': str(e)
            }


class YouTubeStrategy(DataSourceStrategy):
    def create(self, pam_type_object, youtube_url):
        try:
            data_source = DataSource.objects.create(
                type=DataSource.Type.YOUTUBE,
                pam_type=pam_type_object,
                url=youtube_url
            )
            return {
                'type': 'YouTube',
                'url': youtube_url,
                'status': 'success',
                'id': data_source.id,
                'title': data_source.title
            }
        except DataSourceExists as e:
            return {
                'type': 'YouTube',
                'url': youtube_url,
                'status': 'exists',
                'id': e.args[0]['id'],
                'title': e.args[0]['title']
            }
        except Exception as e:
            logger.error(f'Error processing YouTube URL {youtube_url}: {traceback.format_exc()}')
            return {
                'type': 'YouTube',
                'url': youtube_url,
                'status': 'error',
                'message': str(e)
            }