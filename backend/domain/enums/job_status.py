"""Job status enums for the Railway Data Quality System."""
from enum import Enum


class JobStatus(Enum):
    """Enum representing job execution status."""
    PENDING = 'pending'
    RUNNING = 'running'
    COMPLETED = 'completed'
    FAILED = 'failed'
    CANCELLED = 'cancelled'
    RETRY = 'retry'


class ProcessingMode(Enum):
    """Enum representing processing mode options."""
    LOCAL = 'local'
    HADOOP = 'hadoop'
    SPARK = 'spark'
    DATAFRAME = 'dataframe'


class DatasetStatus(Enum):
    """Enum representing dataset status."""
    UPLOADING = 'uploading'
    PROCESSING = 'processing'
    COMPLETED = 'completed'
    FAILED = 'failed'
    ARCHIVED = 'archived'