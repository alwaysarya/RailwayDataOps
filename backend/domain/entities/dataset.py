"""Dataset entity representing a railway dataset in the system."""
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime, UTC


@dataclass
class Dataset:
    """Represents a railway dataset entity."""
    id: str
    name: str
    description: str = ''
    filename: str = ''
    filepath: str = ''
    status: str = 'pending'  # pending, processing, completed, failed
    mode: str = 'local'  # local, hadoop, spark
    
    # Metadata
    row_count: int = 0
    column_count: int = 0
    missing_values: int = 0
    duplicate_count: int = 0
    quality_score: Optional[float] = None
    
    # Timestamps
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    processed_at: Optional[datetime] = None
    
    # Processing information
    processing_job_id: Optional[str] = None
    quality_rules: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert dataset to dictionary representation."""
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'filename': self.filename,
            'filepath': self.filepath,
            'status': self.status,
            'mode': self.mode,
            'row_count': self.row_count,
            'column_count': self.column_count,
            'missing_values': self.missing_values,
            'duplicate_count': self.duplicate_count,
            'quality_score': self.quality_score,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'processed_at': self.processed_at.isoformat() if self.processed_at else None,
            'processing_job_id': self.processing_job_id,
            'quality_rules': self.quality_rules,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Dataset':
        """Create dataset from dictionary."""
        return cls(
            id=data.get('id', ''),
            name=data.get('name', ''),
            description=data.get('description', ''),
            filename=data.get('filename', ''),
            filepath=data.get('filepath', ''),
            status=data.get('status', 'pending'),
            mode=data.get('mode', 'local'),
            row_count=data.get('row_count', 0),
            column_count=data.get('column_count', 0),
            missing_values=data.get('missing_values', 0),
            duplicate_count=data.get('duplicate_count', 0),
            quality_score=data.get('quality_score'),
            created_at=datetime.fromisoformat(data.get('created_at')) if data.get('created_at') else datetime.now(UTC),
            updated_at=datetime.fromisoformat(data.get('updated_at')) if data.get('updated_at') else datetime.now(UTC),
            processed_at=datetime.fromisoformat(data.get('processed_at')) if data.get('processed_at') else None,
            processing_job_id=data.get('processing_job_id'),
            quality_rules=data.get('quality_rules', []),
        )