"""Advanced data quality rules engine endpoints (Feature 02).

Provides CRUD for rule definitions plus per-dataset rule evaluation and
evaluation history. Every response is generated from real dataset contents.
"""
from flask import Blueprint, request

from backend.api.v1.responses import fail, internal_error, ok
from backend.services import quality_rules_service as rules
from backend.services.dataset_service import DatasetError
from backend.services.quality_rules_service import RuleError

bp = Blueprint('quality_rules', __name__, url_prefix='/api/v1')


def _handle(exc):
    if isinstance(exc, (RuleError, DatasetError)):
        return fail(exc.message, exc.status_code)
    return internal_error('Rule engine request failed')


@bp.route('/rules', methods=['GET'])
def list_rules():
    dimension = request.args.get('dimension')
    enabled_only = (request.args.get('enabled') or '').strip().lower() in ('1', 'true', 'yes', 'on')
    try:
        items = rules.list_rules(dimension=dimension, enabled_only=enabled_only)
    except RuleError as exc:
        return _handle(exc)
    return ok({'rules': items, 'count': len(items)})


@bp.route('/rules/meta', methods=['GET'])
def rule_meta():
    return ok(rules.rule_meta())


@bp.route('/rules', methods=['POST'])
def create_rule():
    payload = request.get_json(silent=True) or {}
    try:
        rule = rules.create_rule(payload)
    except RuleError as exc:
        return _handle(exc)
    return ok({'rule': rule}, 201)


@bp.route('/rules/<rule_id>', methods=['GET'])
def get_rule(rule_id):
    try:
        return ok({'rule': rules.get_rule(rule_id)})
    except RuleError as exc:
        return _handle(exc)


@bp.route('/rules/<rule_id>', methods=['PUT', 'PATCH'])
def update_rule(rule_id):
    payload = request.get_json(silent=True) or {}
    try:
        return ok({'rule': rules.update_rule(rule_id, payload)})
    except RuleError as exc:
        return _handle(exc)


@bp.route('/rules/<rule_id>', methods=['DELETE'])
def delete_rule(rule_id):
    try:
        rules.delete_rule(rule_id)
    except RuleError as exc:
        return _handle(exc)
    return ok({'deleted': rule_id})


@bp.route('/datasets/<dataset_id>/rules/evaluation', methods=['GET'])
def evaluate(dataset_id):
    source = (request.args.get('source') or 'original').strip().lower()
    if source not in ('original', 'cleaned'):
        return fail("Invalid source. Use 'original' or 'cleaned'.", 400)
    refresh = (request.args.get('refresh') or '').strip().lower() in ('1', 'true', 'yes', 'on')
    try:
        evaluation = rules.get_evaluation(dataset_id, source=source, refresh=refresh)
    except (RuleError, DatasetError) as exc:
        return _handle(exc)
    except Exception as exc:  # noqa: BLE001 - never leak a traceback
        return _handle(exc)
    return ok({'evaluation': evaluation})


@bp.route('/datasets/<dataset_id>/rules/history', methods=['GET'])
def history(dataset_id):
    try:
        limit = int(request.args.get('limit') or 20)
    except (TypeError, ValueError):
        return fail('limit must be an integer.', 400)
    try:
        runs = rules.list_evaluations(dataset_id, limit=limit)
    except (RuleError, DatasetError) as exc:
        return _handle(exc)
    return ok({'evaluations': runs, 'count': len(runs)})
