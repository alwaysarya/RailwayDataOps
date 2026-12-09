"""System status / health information for the Settings screen."""
import os
import platform
import sys
from pathlib import Path
from typing import Any, Dict

from backend.core.config import BaseConfig
from backend.core.version import version_info
from backend.integrations.hadoop.hadoop_health import full_status
from backend.services import dataset_service


def _dir_status(path: Path) -> Dict[str, Any]:
    p = Path(path)
    return {'path': str(p), 'exists': p.exists(), 'writable': os.access(str(p), os.W_OK) if p.exists() else False}


def get_system_status(force: bool = False) -> Dict[str, Any]:
    hadoop = full_status(force=force)
    stats = dataset_service.storage_stats()

    def _human(nbytes: int) -> str:
        size = float(nbytes)
        for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
            if size < 1024 or unit == 'TB':
                return f'{size:.1f} {unit}'
            size /= 1024
        return f'{nbytes} B'

    storage_total = sum(stats.values())
    return {
        'application': {
            'status': 'running',
            'name': 'RailGuard',
            'version': version_info()['version'],
            'build': version_info()['build'],
            'python_version': sys.version.split()[0],
            'platform': platform.platform(),
        },
        'java': hadoop['java'],
        'hadoop': hadoop['hadoop'],
        'streaming_jar': hadoop['streaming_jar'],
        'hdfs': hadoop['hdfs'],
        'yarn': hadoop['yarn'],
        'hadoop_available': hadoop['available'],
        'hadoop_detail': hadoop.get('detail'),
        'execution_mode': hadoop.get('execution_mode'),
        'wsl': hadoop.get('wsl'),
        'config': {
            'execution_mode': hadoop.get('execution_mode'),
            'hadoop_home': BaseConfig.effective_hadoop_home() or '(not set)',
            'native_hadoop_home': BaseConfig.HADOOP_HOME or '(not set)',
            'wsl_distro': BaseConfig.WSL_DISTRO or '(default)',
            'wsl_user': BaseConfig.WSL_USER or '(default)',
            'wsl_hadoop_home': BaseConfig.WSL_HADOOP_HOME or '(not set)',
            'wsl_java_home': BaseConfig.WSL_JAVA_HOME or '(not set)',
            'wsl_conf_dir': BaseConfig.effective_hadoop_conf_dir() or '(not set)',
            'yarn_rm_address': BaseConfig.YARN_RM_ADDRESS,
            'hdfs_namenode_address': BaseConfig.HDFS_NAMENODE_ADDRESS,
            'max_upload_mb': BaseConfig.MAX_CONTENT_LENGTH // (1024 * 1024),
            'hadoop_integration_enabled': BaseConfig.ENABLE_HADOOP_INTEGRATION,
            'database_backend': BaseConfig.database_backend(),
            'database_migrations_required': BaseConfig.DATABASE_MIGRATIONS_REQUIRED,
        },
        'storage': {
            'raw': stats['raw_bytes'], 'processed': stats['processed_bytes'],
            'quarantine': stats['quarantine_bytes'], 'reports': stats['reports_bytes'],
            'total': storage_total, 'total_human': _human(storage_total),
        },
        'directories': {
            'uploads': _dir_status(BaseConfig.UPLOAD_DIR),
            'processed': _dir_status(BaseConfig.PROCESSED_DIR),
            'quarantine': _dir_status(BaseConfig.QUARANTINE_DIR),
            'reports': _dir_status(BaseConfig.OUTPUT_DIR),
        },
    }
