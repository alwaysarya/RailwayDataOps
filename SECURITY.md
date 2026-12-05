# Security Policy

## Supported Versions

Use this table to determine which versions of this project are currently
receiving security updates.

| Version | Supported | Security Updates |
| ------- | --------- | ---------------- |
| 1.0.x   | ✅ Yes    | Critical fixes   |
| 0.9.x   | ❌ No     | None             |

## Reporting a Vulnerability

Please report security vulnerabilities via the [GitHub Security Advisory
Framework](https://github.com/features/security/advisories) or by emailing
security@railway-dq-system.org.

We appreciate your responsible disclosure and will:

1. Acknowledge receipt within 48 hours
2. Assess the severity and impact
3. Provide a timeline for a fix
4. Coordinate disclosure with affected parties

## Security Best Practices

### Data Validation
- All input data is validated against schema before processing
- File size limits enforced (50MB maximum)
- CSV format validation only
- Path traversal prevention in file operations

### Authentication
- Bearer token authentication for API endpoints
- Token expiration and rotation
- Rate limiting on sensitive endpoints
- HTTPS enforcement in production

### Dependency Management
- Regular dependency updates
- Vulnerability scanning with safety and bandit
- Pinning critical dependencies
- Virtual environment isolation

### Secrets Management
- No hardcoded secrets in source code
- Environment variables for configuration
- .env.example without real values
- Secret scanning in CI/CD pipelines

## Security Contacts

- **Security Issues**: security@railway-dq-system.org
- ** vulnerability disclosures**: GitHub Security Advisories
- **General questions**: contact@railway-dq-system.org

## Last Updated

2024-01-15