"""HDFS client that works with native Hadoop or Hadoop inside WSL2."""
from __future__ import annotations

import logging
import subprocess  # Hadoop/WSL adapter; argument arrays, never shell=True  # nosec B404
from typing import Any, Dict, List, Optional

from backend.core.config import BaseConfig
from backend.integrations.hadoop.hadoop_health import find_hadoop_bin
from backend.integrations.hadoop.wsl_adapter import run_wsl, windows_to_wsl_path

logger = logging.getLogger(__name__)


class HDFSClient:
    """Small HDFS client used by scripts and optional integrations."""

    def __init__(self, hadoop_home: Optional[str] = None, namespace: str = 'railway_data'):
        self.mode = BaseConfig.effective_execution_mode()
        self.hadoop_home = hadoop_home or BaseConfig.effective_hadoop_home()
        self.namespace = namespace
        self.hdfs_bin = find_hadoop_bin('hdfs')

    def _run(self, *args: str, timeout: int = 30) -> Dict[str, Any]:
        """Run ``hdfs dfs ...`` and return a normalised result."""
        if not self.hdfs_bin:
            return {'ok': False, 'stdout': '', 'stderr': 'hdfs binary not found',
                    'returncode': None}
        command = [self.hdfs_bin, 'dfs', *args]
        logger.debug('Running HDFS command: %s', command)
        if self.mode == 'wsl':
            return run_wsl(command, timeout=timeout, include_hadoop_env=True)
        try:
            result = subprocess.run(  # fixed command plus argument array, no shell  # nosec B603
                command,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=timeout,
            )
            return {
                'ok': result.returncode == 0,
                'stdout': (result.stdout or '').strip(),
                'stderr': (result.stderr or '').strip(),
                'returncode': result.returncode,
            }
        except subprocess.TimeoutExpired:
            logger.error('HDFS command timed out: %s', args)
            return {'ok': False, 'stdout': '', 'stderr': 'timeout', 'returncode': None}
        except OSError as exc:
            logger.error('HDFS command failed: %s', exc)
            return {'ok': False, 'stdout': '', 'stderr': str(exc), 'returncode': None}

    def _local_path(self, path: str) -> str:
        return windows_to_wsl_path(path) if self.mode == 'wsl' else str(path)

    def put(self, local_path: str, hdfs_path: str, overwrite: bool = False) -> bool:
        """Upload a file from local to HDFS."""
        cmd_args = ['-put', '-f'] if overwrite else ['-put']
        cmd_args.extend([self._local_path(local_path), str(hdfs_path)])
        return self._run(*cmd_args)['ok']

    def get(self, hdfs_path: str, local_path: str) -> bool:
        """Download a file from HDFS to local."""
        return self._run('-get', str(hdfs_path), self._local_path(local_path))['ok']

    def list_directory(self, hdfs_path: str) -> Optional[List[str]]:
        """List contents of an HDFS directory."""
        result = self._run('-ls', str(hdfs_path))
        if not result['ok']:
            return None
        files: List[str] = []
        for line in (result['stdout'] or '').splitlines():
            # HDFS ls format: permissions user group size date time name
            parts = line.split()
            if len(parts) >= 8:
                filename = parts[-1]
                if filename not in ('.', '..'):
                    files.append(filename)
        return files

    def makedirs(self, hdfs_path: str) -> bool:
        return self._run('-mkdir', '-p', str(hdfs_path))['ok']

    def delete(self, hdfs_path: str, recursive: bool = False) -> bool:
        cmd_args = ['-rm']
        if recursive:
            cmd_args.append('-r')
        cmd_args.append(str(hdfs_path))
        return self._run(*cmd_args)['ok']

    def rename(self, source_path: str, destination_path: str) -> bool:
        return self._run('-mv', str(source_path), str(destination_path))['ok']
