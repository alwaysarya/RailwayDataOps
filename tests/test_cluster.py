"""Feature 07 — Hadoop cluster monitoring tests.

The parsers are verified against the exact text the Hadoop client prints, so the
numbers surfaced in the UI are never invented. Live probes are only asserted
when the cluster is genuinely reachable; the unavailable path is always covered
so an honest "not reachable" report is guaranteed on hosts without Hadoop.
"""
from backend.integrations.hadoop import hadoop_health
from backend.services import cluster_service

DFS_REPORT = """
Configured Capacity: 1081101176832 (1006.85 GB)
Present Capacity: 1016557806242 (946.74 GB)
DFS Remaining: 1016550309888 (946.74 GB)
DFS Used: 7496354 (7.15 MB)
DFS Used%: 0.00%
Replicated Blocks:
\tUnder replicated blocks: 10
\tBlocks with corrupt replicas: 0
\tMissing blocks: 0
\tMissing blocks (with replication factor 1): 0
\tPending deletion blocks: 0

-------------------------------------------------
Live datanodes (1):

Name: 127.0.0.1:9866 (localhost)
Hostname: ZEPHYRUS-G14.localdomain
Decommission Status : Normal
Configured Capacity: 1081101176832 (1006.85 GB)
DFS Used: 7496354 (7.15 MB)
Non DFS Used: 9551015262 (8.90 GB)
DFS Remaining: 1016550309888 (946.74 GB)
DFS Used%: 0.00%
DFS Remaining%: 94.03%
Last contact: Sun Dec 06 06:11:53 UTC 2026
Num of Blocks: 100
"""

YARN_NODES = """
Total Nodes:1
         Node-Id\t     Node-State\tNode-Http-Address\tNumber-of-Running-Containers
ZEPHYRUS-G14.localdomain:39461\t        RUNNING\tZEPHYRUS-G14.localdomain:8042\t                           1
Detailed Node Information :
\tConfigured Resources : <memory:8192, vCores:8>
\tAllocated Resources : <memory:2048, vCores:1>
\tResource Utilization by Node : PMem:2689 MB, VMem:2689 MB, VCores:6.017964
\tNode-Labels :
"""

YARN_APPS = """
Total number of applications (application-types: [], states: [RUNNING, FINISHED]):
                Application-Id\t    Application-Name\t    Application-Type\t      User\t     Queue\t             State\t       Final-State\t       Progress\t                       Tracking-URL
application_1796534817978_0002\tstreamjob11275950441885974355.jar\t           MAPREDUCE\t     ayush\troot.default\t          FINISHED\t         SUCCEEDED\t           100%\thttp://ZEPHYRUS-G14.localdomain:19888/jobhistory/job/job_1796534817978_0002
application_1796534817978_0009\tstreamjob train cleaning.jar\t           MAPREDUCE\t     ayush\troot.default\t           RUNNING\t         UNDEFINED\t             0%\tN/A
"""

QUEUE_STATUS = """
Queue Information :
Scheduler Name : CapacityScheduler
Queue Name : default
Queue Path : root.default
\tState : RUNNING
\tCapacity : 100.00%
\tCurrent Capacity : 50.00%
\tMaximum Capacity : 100.00%
\tWeight : -1.00
\tPreemption : disabled
"""


def test_dfsadmin_report_is_parsed_from_real_output():
    parsed = cluster_service.parse_dfsadmin_report(DFS_REPORT)

    assert parsed['parsed'] is True
    assert parsed['capacity_bytes'] == 1081101176832
    assert parsed['used_bytes'] == 7496354
    assert parsed['remaining_bytes'] == 1016550309888
    assert parsed['used_percent'] == 0.0
    assert parsed['remaining_percent'] == 100.0
    assert parsed['blocks']['under_replicated'] == 10
    assert parsed['blocks']['missing'] == 0
    assert parsed['live_count'] == 1
    assert parsed['dead_count'] == 0
    assert len(parsed['datanodes']) == 1
    node = parsed['datanodes'][0]
    assert node['name'].startswith('127.0.0.1:9866')
    assert node['hostname'] == 'ZEPHYRUS-G14.localdomain'
    assert node['decommission_status'] == 'Normal'
    assert node['remaining_percent'] == 94.03
    assert node['blocks'] == 100


def test_safemode_is_parsed():
    assert cluster_service.parse_safemode('Safe mode is ON') == 'ON'
    assert cluster_service.parse_safemode('Safe mode is OFF') == 'OFF'
    assert cluster_service.parse_safemode('no safe mode here') is None


def test_yarn_nodemanagers_are_parsed():
    parsed = cluster_service.parse_yarn_nodes(YARN_NODES)

    assert parsed['total_nodes'] == 1
    assert parsed['running_nodes'] == 1
    assert parsed['unhealthy_nodes'] == 0
    assert len(parsed['nodes']) == 1
    node = parsed['nodes'][0]
    assert node['id'] == 'ZEPHYRUS-G14.localdomain:39461'
    assert node['state'] == 'RUNNING'
    assert node['containers'] == 1
    assert node['memory_configured_mb'] == 8192
    assert node['vcores_configured'] == 8
    assert node['memory_allocated_mb'] == 2048
    assert node['vcores_allocated'] == 1


def test_yarn_applications_and_counts_are_parsed():
    apps = cluster_service.parse_yarn_apps(YARN_APPS)

    assert [app['id'] for app in apps] == [
        'application_1796534817978_0009',
        'application_1796534817978_0002',
    ]
    running = apps[0]
    assert running['name'] == 'streamjob train cleaning.jar'
    assert running['type'] == 'MAPREDUCE'
    assert running['user'] == 'ayush'
    assert running['queue'] == 'root.default'
    assert running['state'] == 'RUNNING'
    assert running['progress'] == 0
    assert running['tracking_url'] is None

    finished = apps[1]
    assert finished['state'] == 'FINISHED'
    assert finished['final_state'] == 'SUCCEEDED'
    assert finished['progress'] == 100
    assert finished['tracking_url'].endswith('job_1796534817978_0002')

    counts = cluster_service.count_apps(apps)
    assert counts['total'] == 2
    assert counts['active'] == 1
    assert counts['running'] == 1
    assert counts['finished'] == 1


def test_queue_status_is_parsed():
    parsed = cluster_service.parse_queue_status(QUEUE_STATUS)

    assert parsed['available'] is True
    assert parsed['scheduler'] == 'CapacityScheduler'
    assert parsed['name'] == 'default'
    assert parsed['state'] == 'RUNNING'
    assert parsed['capacity_percent'] == 100.0
    assert parsed['current_capacity_percent'] == 50.0
    assert parsed['maximum_capacity_percent'] == 100.0
    assert parsed['preemption'] == 'disabled'
    assert cluster_service.parse_queue_status('')['available'] is False


def test_cluster_metadata_describes_read_only_probes(client):
    response = client.get('/api/v1/cluster/meta')
    assert response.status_code == 200
    data = response.get_json()['data']

    assert data['read_only'] is True
    assert data['cache_ttl_seconds'] >= 0
    assert data['execution_mode'] in ('wsl', 'native')
    paths = {endpoint['path'] for endpoint in data['endpoints']}
    assert '/api/v1/cluster/overview' in paths
    assert '/api/v1/cluster/nodes' in paths
    assert '/api/v1/cluster/applications' in paths
    probe_ids = {probe['id'] for probe in data['probes']}
    assert {'hdfs_report', 'yarn_nodes', 'yarn_apps', 'yarn_queue'} <= probe_ids


def test_unavailable_cluster_is_reported_honestly(client, monkeypatch):
    cluster_service.clear_cache()
    monkeypatch.setattr(
        cluster_service, '_hdfs_snapshot',
        lambda: cluster_service._empty_hdfs('HDFS connection refused'),
    )
    monkeypatch.setattr(
        cluster_service, '_yarn_snapshot',
        lambda: cluster_service._empty_yarn('YARN connection refused'),
    )

    data = client.get('/api/v1/cluster/overview?refresh=1').get_json()['data']
    assert data['available'] is False
    assert data['hdfs']['available'] is False
    assert data['yarn']['available'] is False
    codes = {warning['code'] for warning in data['warnings']}
    assert {'hdfs_unavailable', 'yarn_unavailable'} <= codes
    assert 'HDFS connection refused' in data['detail']
    cluster_service.clear_cache()


def test_live_overview_and_nodes_when_cluster_is_available(client):
    cluster_service.clear_cache()
    overview = client.get('/api/v1/cluster/overview?refresh=1').get_json()['data']
    nodes = client.get('/api/v1/cluster/nodes').get_json()['data']

    assert overview['available'] == hadoop_health.is_available()
    assert overview['hdfs']['available'] == hadoop_health.full_status()['hdfs']['available']
    assert overview['yarn']['available'] == hadoop_health.full_status()['yarn']['available']
    assert isinstance(overview['warnings'], list)
    assert nodes['hdfs']['datanodes'] == overview['hdfs']['datanodes']
    assert nodes['yarn']['nodes'] == overview['yarn']['nodes']

    if overview['available']:
        assert overview['hdfs']['detail']
        assert overview['yarn']['detail']
        assert overview['hdfs']['live_count'] >= 1
        assert overview['hdfs']['capacity_bytes'] > 0
        assert overview['yarn']['total_nodes'] >= 1
        assert overview['yarn']['running_nodes'] >= 1
        assert overview['yarn']['queue']['available'] is True
    else:
        assert overview['detail']


def test_applications_endpoint_validates_and_filters(client, monkeypatch):
    fake = {
        'available': True,
        'detail': 'YARN ResourceManager reachable',
        'checked_at': '2026-12-06T00:00:00+00:00',
        'cache_ttl_seconds': 20,
        'yarn': {'applications': cluster_service.parse_yarn_apps(YARN_APPS)},
    }
    monkeypatch.setattr(cluster_service, 'overview', lambda refresh=False: fake)

    for bad in ('0', '101', 'abc'):
        assert client.get(
            f'/api/v1/cluster/applications?limit={bad}'
        ).status_code == 400
    assert client.get(
        '/api/v1/cluster/applications?state=bogus'
    ).status_code == 400

    all_apps = client.get('/api/v1/cluster/applications').get_json()['data']
    assert all_apps['count'] == 2
    assert all_apps['counts']['total'] == 2

    active = client.get(
        '/api/v1/cluster/applications?state=active&limit=1'
    ).get_json()['data']
    assert active['state'] == 'active'
    assert active['count'] == 1
    assert active['applications'][0]['state'] == 'RUNNING'
