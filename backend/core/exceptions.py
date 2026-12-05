"""Custom exceptions for the Railway Data Quality System."""
from typing import Optional, Dict, Any


class RailwayDataQualityException(Exception):
    """Base exception for the Railway Data Quality System."""
    
    def __init__(self, 
                 message: str,
                 error_code: str = 'RQ000',
                 status_code: int = 500,
                 details: Optional[Dict[str, Any]] = None):
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)


class ValidationException(RailwayDataQualityException):
    """Exception raised for validation errors."""
    
    def __init__(self, message: str, details: Optional[Dict] = None):
        super().__init__(
            message=message,
            error_code='RQ010',
            status_code=400,
            details=details
        )


class NotFoundException(RailwayDataQualityException):
    """Exception raised when a resource is not found."""
    
    def __init__(self, resource: str, identifier: Any = None):
        message = f'{resource}'
        if identifier:
            message += f' with identifier {identifier} not found'
        super().__init__(
            message=message,
            error_code='RQ011',
            status_code=404,
            details={'resource': resource, 'identifier': str(identifier)}
        )


class ConflictException(RailwayDataQualityException):
    """Exception raised when there's a conflict with current state."""
    
    def __init__(self, message: str, details: Optional[Dict] = None):
        super().__init__(
            message=message,
            error_code='RQ012',
            status_code=409,
            details=details
        )


class ExternalServiceException(RailwayDataQualityException):
    """Exception raised when an external service fails."""
    
    def __init__(self, service: str, message: str, details: Optional[Dict] = None):
        super().__init__(
            message=f'{service}: {message}',
            error_code='RQ013',
            status_code=502,
            details={'service': service, **(details or {})}
        )


class ProcessingException(RailwayDataQualityException):
    """Exception raised for processing errors."""
    
    def __init__(self, step: str, message: str, details: Optional[Dict] = None):
        super().__init__(
            message=f'Processing error in {step}: {message}',
            error_code='RQ014',
            status_code=500,
            details={'step': step, **(details or {})}
        )