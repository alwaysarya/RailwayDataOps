# Contributing Guide

## Development Setup

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Install dev dependencies: `pip install -r requirements-dev.txt`
4. Run tests: `pytest`
5. Code style: `black . && isort . && pylint backend/`
6. Commit with descriptive message
7. Push and create Pull Request

## Branching Strategy
- `main`: Production-ready code
- `develop`: Development branch for features
- `feature/*`: New features
- `bugfix/*`: Bug fixes
- `hotfix/*`: Production hotfixes

## Pull Request Process
1. Ensure all tests pass: `pytest --cov=backend`
2. Update documentation if needed
3. Add/update secrets in `.env.example`
4. Request review from at least one maintainer
5. Address review feedback
6. Merge after all checks pass

## Code Style
- Follow [Google Python Style Guide](https://google.github.io/styleguide/python.html)
- Use type hints for function signatures
- Document all public modules and classes
- Keep functions focused and under 100 lines
- Add docstrings to all classes and methods

## Reporting Issues
- Use the [Issue Tracker](https://github.com/railway-data-quality/railway-dq-system/issues)
- Include version, environment, and steps to reproduce
- Include relevant logs and error messages

## License Contributions
All contributions must be licensed under the [MIT License](LICENSE).