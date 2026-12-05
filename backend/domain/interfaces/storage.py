"""Storage interface for the Railway Data Quality System."""
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List
from pathlib import Path


class StorageInterface(ABC):
    """Abstract storage interface for data persistence."""
    
    @abstractmethod
    def save(self, key: str, data: bytes, metadata: Optional[Dict] = None) -> str:
        """Save data to storage.
        
        Args:
            key: Storage key/identifier
            data: Binary data to store
            metadata: Optional metadata dictionary
            
        Returns:
            Storage path or key where data was saved
        """
        pass
    
    @abstractmethod
    def retrieve(self, key: str) -> Optional[bytes]:
        """Retrieve data from storage.
        
        Args:
            key: Storage key/identifier
            
        Returns:
            Binary data if found, None otherwise
        """
        pass
    
    @abstractmethod
    def delete(self, key: str) -> bool:
        """Delete data from storage.
        
        Args:
            key: Storage key/identifier
            
        Returns:
            True if deletion successful, False otherwise
        """
        pass
    
    @abstractmethod
    def list_keys(self, prefix: Optional[str] = None) -> List[str]:
        """List storage keys.
        
        Args:
            prefix: Optional prefix to filter keys
            
        Returns:
            List of storage keys
        """
        pass


class FilesystemStorage(StorageInterface):
    """Filesystem-based storage implementation."""
    
    def __init__(self, base_path: str = None):
        self.base_path = Path(base_path) if base_path else Path.cwd()
    
    def save(self, key: str, data: bytes, metadata: Optional[Dict] = None) -> str:
        """Save data to filesystem."""
        target_path = self.base_path / key
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(data)
        return str(target_path)
    
    def retrieve(self, key: str) -> Optional[bytes]:
        """Retrieve data from filesystem."""
        target_path = self.base_path / key
        if target_path.exists():
            return target_path.read_bytes()
        return None
    
    def delete(self, key: str) -> bool:
        """Delete file from filesystem."""
        target_path = self.base_path / key
        if target_path.exists():
            target_path.unlink()
            return True
        return False
    
    def list_keys(self, prefix: Optional[str] = None) -> List[str]:
        """List files in filesystem directory."""
        if prefix:
            path = self.base_path / prefix
            if path.exists():
                return [p.relative_to(self.base_path) for p in path.rglob('*') if p.is_file()]
        return []