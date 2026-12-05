"""HTML page routes for the RailGuard application screens."""
from flask import Blueprint, redirect, render_template

bp = Blueprint('pages', __name__)


@bp.route('/', methods=['GET'])
def landing_page():
    return render_template('index.html')


@bp.route('/dashboard', methods=['GET'])
def dashboard_page():
    return render_template('dashboard.html')


@bp.route('/result', methods=['GET'])
def dashboard_alias():
    return redirect('/dashboard')


@bp.route('/datasets', methods=['GET'])
def datasets_page():
    return render_template('datasets.html')


@bp.route('/datasets/<dataset_id>', methods=['GET'])
def dataset_detail_page(dataset_id):
    return render_template('dataset_detail.html', dataset_id=dataset_id)


@bp.route('/upload', methods=['GET'])
def upload_page():
    return render_template('upload.html')


@bp.route('/cleaning', methods=['GET'])
def cleaning_page():
    return render_template('cleaning.html')


@bp.route('/jobs', methods=['GET'])
def jobs_page():
    return render_template('jobs.html')


@bp.route('/jobs/<job_id>', methods=['GET'])
def job_detail_page(job_id):
    return render_template('job_detail.html', job_id=job_id)


@bp.route('/analytics', methods=['GET'])
def analytics_page():
    return render_template('analytics.html')


@bp.route('/reports', methods=['GET'])
def reports_page():
    return render_template('reports.html')


@bp.route('/settings', methods=['GET'])
def settings_page():
    return render_template('settings.html')


@bp.route('/about', methods=['GET'])
def about_page():
    return render_template('about.html')
