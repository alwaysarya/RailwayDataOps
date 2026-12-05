"""Optional MapReduce helpers.

Hadoop Streaming uses the default HashPartitioner on the mapper key. Because the
mapper key is the normalised full record, identical records always hash to the
same partition, so no custom partitioner is required for correctness. These
helpers are provided for completeness/testing and document that property.
"""
import zlib


def partition_for_key(key: str, num_partitions: int) -> int:
    """Deterministic partition id mirroring the default hash partitioner."""
    if num_partitions <= 1:
        return 0
    return zlib.crc32(key.encode('utf-8')) % num_partitions


def identical_keys_share_partition(key_a: str, key_b: str, num_partitions: int) -> bool:
    return key_a == key_b and partition_for_key(key_a, num_partitions) == partition_for_key(key_b, num_partitions)
