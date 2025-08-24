import os
import sys

import django

# Add the project base directory to the Python path
sys.path.append('/workspaces/backend/src/backend')
sys.path.append('/workspaces/backend/src')
sys.path.append('/workspace/backend')

# Set the Django settings module
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")

# Configure Django
django.setup()

from core.data_sources  import youtube_content_extraction


# from langchain_community.document_loaders import YoutubeLoader, PyPDFLoader

# YoutubeLoader.from_youtube_url(
#             "https://www.youtube.com/watch?v=Gjnup-PuquQ",
#         ).load()

res = youtube_content_extraction("https://www.youtube.com/watch?v=fERehUJGNiQ")

print(res)