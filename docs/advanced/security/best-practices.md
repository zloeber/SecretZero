# Security Best Practices

- Use least-privilege credentials
- Separate dev and prod secret stores
- Avoid secrets in logs or debug output
- Review drift and rotation reports regularly
- Treat `standard` lockfile fingerprints as guessable metadata for predictable secrets; use `keyed` or `none` when that matters. See [Fingerprint Policies](../../user-guide/fingerprint-policies.md).
