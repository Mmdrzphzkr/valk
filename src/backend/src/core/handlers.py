import datetime
from rest_framework.response import Response
from rest_framework import status
from django.http import StreamingHttpResponse

def format_date_updated(date_updated: datetime) -> str:
    return date_updated.strftime('%-d %B %Y') if date_updated else None

class BaseResponseHandler:
    """Base class for response handlers with common functionality"""
    @staticmethod
    def handle_error_response(error_msg, status_code=status.HTTP_400_BAD_REQUEST):
        """Handles error responses with configurable status code"""
        return Response({'msg': str(error_msg)}, status=status_code)

    @staticmethod
    def handle_success_response(message, data=None, status_code=status.HTTP_200_OK):
        """Handles success responses with optional data"""
        response = {'msg': message}
        if data:
            response.update(data)
        return Response(response, status=status_code)

class APIResponseHandler(BaseResponseHandler):
    """Handles formatting and returning API responses"""

    @staticmethod
    def handle_stream_response(content):
        """Handles streaming responses"""
        return StreamingHttpResponse(
            content,
            content_type='text/event-stream'
        )

    @staticmethod
    def handle_non_stream_response(content):
        """Handles non-streaming responses"""
        return Response({
            'content': content,
        })
