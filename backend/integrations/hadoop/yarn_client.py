"""YARN client that works with native Hadoop or Hadoop inside WSL2."""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Dict, Optional

from backend.core.config import BaseConfig
from backend.integrations.hadoop.hadoop_health import find_hadoop_bin, find_streaming_jar
from backend.integrations.hadoop.hadoop_runner import _run_command
from backend.integrations.hadoop.wsl_adapter import windows_to_wsl_path

logger = logging.getLogger(__name__)


class YARNClient:
    """Submit and inspect Hadoop Streaming jobs through YARN."""

    def __init__(self, hadoop_home: Optional[str] = None,
                 rm_address: Optional[str] = None):
        self.mode = BaseConfig.effective_execution_mode()
        self.hadoop_home = hadoop_home or BaseConfig.effective_hadoop_home()
        self.rm_address = rm_address or BaseConfig.YARN_RM_ADDRESS
        self.hadoop_cmd = find_hadoop_bin('hadoop')

    def _script(self, path: str) -> str:
        if self.mode == 'wsl':
            return windows_to_wsl_path(path)
        return str(path)

    def submit_mapreduce_job(self,
                             job_client: str,
                             mapper: str,
                             reducer: str,
                             input_path: str,
                             output_path: str,
                             combiner: Optional[str] = None,
                             num_reducers: int = 1) -> Optional[Dict[str, Any]]:
        """Submit a Hadoop Streaming job to YARN."""
        if not self.hadoop_cmd:
            logger.error('hadoop binary not found')
            return {'job_id': None, 'status': 'failed', 'error': 'hadoop binary not found'}
        jar = find_streaming_jar()
        if not jar:
            logger.error('hadoop-streaming jar not found')
            return {'job_id': None, 'status': 'failed', 'error': 'streaming jar not found'}

        cmd = [
            self.hadoop_cmd, 'jar', jar,
            '-mapper', self._script(mapper),
            '-reducer', self._script(reducer),
            '-input', str(input_path),
            '-output', str(output_path),
            '-jobconf', f'mapreduce.job.reduces={num_reducers}',
        ]
        if combiner:
            cmd.extend(['-combiner', self._script(combiner)])

        logger.info('Submitting YARN MapReduce job: %s...', ' '.join(cmd[:10]))
        try:
            result = _run_command(cmd, timeout=300)
        except Exception as exc:  # noqa: BLE001
            logger.error('YARN job submission exception: %s', exc)
            return {'job_id': None, 'status': 'error', 'error': str(exc)}

        output = (result['stdout'] or '') + (result['stderr'] or '')
        match = re.search(r'job_\d+_\d+', output)
        job_id = match.group(0) if match else f'job_{int(time.time())}'
        if result['returncode'] == 0:
            return {
                'job_id': job_id,
                'status': 'submitted',
                'command': ' '.join(cmd),
                'exit_code': result['returncode'],
            }
        logger.error('YARN job submission failed: %s', result['stderr'])
        return {
            'job_id': None,
            'status': 'failed',
            'error': (result['stderr'] or 'Unknown error')[:500],
            'exit_code': result['returncode'],
        }

    def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get the status of a YARN job."""
        if not self.hadoop_cmd:
            return None
        try:
            result = _run_command([self.hadoop_cmd, 'job', '-status', job_id], timeout=30)
        except Exception as exc:  # noqa: BLE001
            logger.error('YARN job status check exception: %s', exc)
            return None
        if result['returncode'] != 0 or not result['stdout']:
            logger.error('Failed to get YARN job status: %s', result['stderr'])
            return None
        status_info: Dict[str, str] = {}
        for line in result['stdout'].splitlines():
            if ':' in line:
                key, _, value = line.partition(':')
                status_info[key.strip().replace(' ', '_').lower()] = value.strip()
        return {
            'job_id': job_id,
            'status': status_info.get('job_state', 'unknown'),
            'diagnostics': status_info.get('diagnostics', ''),
            'maps_completed': status_info.get('maps_completed', '0'),
            'reduces_completed': status_info.get('reduces_completed', '0'),
            'map_tasks': status_info.get('map_tasks', '0'),
            'reduce_tasks': status_info.get('reduce_tasks', '0'),
            'exit_code': result['returncode'],
        }

    def kill_job(self, job_id: str) -> bool:
        """Kill a running YARN job."""
        if not self.hadoop_cmd:
            return False
        try:
            result = _run_command([self.hadoop_cmd, 'job', '-kill', job_id], timeout=30)
            return bool(result['ok'])
        except Exception as exc:  # noqa: BLE001
            logger.error('Failed to kill YARN job %s: %s', job_id, exc)
            return False
