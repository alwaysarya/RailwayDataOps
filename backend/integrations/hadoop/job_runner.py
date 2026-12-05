"""Job runner for Hadoop MapReduce jobs (native or WSL)."""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from backend.core.config import BaseConfig
from backend.integrations.hadoop.hadoop_health import find_hadoop_bin, find_streaming_jar
from backend.integrations.hadoop.hadoop_runner import _run_command
from backend.integrations.hadoop.wsl_adapter import windows_to_wsl_path

logger = logging.getLogger(__name__)


class JobRunner:
    """Run Hadoop Streaming jobs through the active execution mode."""

    def _script(self, path: str) -> str:
        if BaseConfig.effective_execution_mode() == 'wsl':
            return windows_to_wsl_path(path)
        return str(path)

    def run_streaming_job(self,
                          mapper: str,
                          reducer: str,
                          input_path: str,
                          output_path: str,
                          combiner: Optional[str] = None,
                          num_reducers: int = 1,
                          timeout: int = 300) -> Dict[str, Any]:
        """Run a Hadoop Streaming job."""
        hadoop = find_hadoop_bin('hadoop')
        jar = find_streaming_jar()
        if not hadoop or not jar:
            return {'success': False, 'error': 'Hadoop client or streaming jar not found'}

        cmd = [
            hadoop, 'jar', jar,
            '-mapper', self._script(mapper),
            '-reducer', self._script(reducer),
            '-input', str(input_path),
            '-output', str(output_path),
            '-jobconf', f'mapreduce.job.reduces={num_reducers}',
        ]
        if combiner:
            cmd.extend(['-combiner', self._script(combiner)])

        logger.info('Running Hadoop Streaming job: %s...', ' '.join(cmd[:10]))
        try:
            result = _run_command(cmd, timeout=timeout)
        except Exception as exc:  # noqa: BLE001
            logger.error('Hadoop job execution error: %s', exc)
            return {'success': False, 'error': str(exc)}

        return {
            'exit_code': result['returncode'],
            'stdout': result['stdout'],
            'stderr': result['stderr'],
            'success': bool(result['ok']),
        }
