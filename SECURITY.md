# Security
Aurora DC v1.0 is a single-user localhost prototype, not a multi-tenant or
production document management platform. Never expose its HTTP server to
the Internet. Keep the database and backups private. The temporary session
token authorizes local writes; do not commit it to a repository or include
it in shared n8n exported workflows. Report vulnerabilities without
publishing sensitive data. Review dependencies and deployment controls
before using real documents.
