"""Upload content validation tests (M2 / Category 11.2)."""
import io

import pytest

from backend.core.upload_validation import (
    UploadContentError,
    sanitize_filename,
    validate_upload_content,
)


def upload(client, content, filename='dataset.csv'):
    return client.post(
        '/api/v1/uploads',
        data={'file': (io.BytesIO(content), filename)},
        content_type='multipart/form-data',
    )


def test_normal_csv_is_accepted(client):
    response = upload(client, b'id,name\n1,Delhi\n2,Mumbai\n')
    assert response.status_code == 201


def test_utf8_bom_csv_is_accepted(client):
    response = upload(client, b'\xef\xbb\xbfid,name\n1,Delhi\n')
    assert response.status_code == 201


def test_utf8_content_is_accepted(client):
    response = upload(client, 'id,city\n1,Δελχι\n'.encode('utf-8'))
    assert response.status_code == 201


def test_nul_bytes_are_rejected(client):
    response = upload(client, b'id,name\n1,\x00bad\n')
    assert response.status_code == 400
    assert 'binary' in response.get_json()['error'].lower()


def test_html_document_disguised_as_csv_is_rejected(client):
    payload = b'<!DOCTYPE html><html><body><script>alert(1)</script></body></html>'
    response = upload(client, payload, filename='page.csv')
    assert response.status_code == 400
    assert response.get_json()['success'] is False


def test_zip_archive_disguised_as_csv_is_rejected(client):
    response = upload(client, b'PK\x03\x04' + b'\x00' * 64, filename='archive.csv')
    assert response.status_code == 400


def test_control_character_swamp_is_rejected(client):
    response = upload(client, b'\x01' * 512 + b'id,name\n1,Delhi\n')
    assert response.status_code == 400


def test_overlong_filename_is_rejected(client):
    response = upload(client, b'id,name\n1,Delhi\n', filename='a' * 300 + '.csv')
    assert response.status_code == 400
    assert 'name' in response.get_json()['error'].lower()


def test_filename_path_traversal_is_stripped():
    assert sanitize_filename('..\\..\\windows\\evil.csv') == 'evil.csv'
    assert sanitize_filename('/tmp/../../etc/passwd.csv') == 'passwd.csv'


def test_filename_control_characters_are_removed():
    assert sanitize_filename('data\x00\x1fname.csv') == 'dataname.csv'


@pytest.mark.parametrize('content', [b'', b'\x00', b'<html>'])
def test_direct_validator_rejects_bad_content(content):
    with pytest.raises(UploadContentError):
        validate_upload_content(content)


def test_direct_validator_accepts_text():
    validate_upload_content(b'a,b\n1,2\n')
