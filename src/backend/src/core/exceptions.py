from rest_framework import status
from rest_framework.exceptions import APIException

class InvalidRequestError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = {"msg": "invalid request"}
    default_code = 'invalidrequest'


class ContentExtractionError(Exception):
    """Base class for content extraction errors."""
    pass

class YouTubeContentExtractionError(ContentExtractionError):
    """Exception raised for errors in YouTube content extraction."""
    pass


class PDFContentExtractionError(ContentExtractionError):
    """Exception raised for errors in PDF content extraction."""
    pass

class PermissionError(Exception):
    """Exception raised for permission errors."""
    pass

class NotFoundError(Exception):
    """Exception raised for not found errors."""
    pass

class ThrottlingException(Exception):
    """Exception raised for throttling errors."""
    pass

class PamNotFoundError(APIException):
    status_code = status.HTTP_404_NOT_FOUND
    default_detail = {"msg": "Pam type not found"}
    default_code = 'pam_not_found'