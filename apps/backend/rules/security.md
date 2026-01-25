---
name: security
description: Always-on security rules for safe code generation, preventing common vulnerabilities and security anti-patterns.
---

# Security Rules

These rules are ALWAYS active to prevent security vulnerabilities.

## CRITICAL: Never Expose Secrets

### Forbidden in Code
- API keys
- Passwords
- Private keys
- OAuth tokens
- Database credentials
- Encryption keys

### Use Instead
- Environment variables
- Secret managers (AWS Secrets, Vault)
- Config files NOT in version control
- `.env` files (in `.gitignore`)

### Example
```typescript
// ❌ NEVER
const apiKey = 'sk-abc123...'

// ✅ ALWAYS
const apiKey = process.env.API_KEY
```

## Input Validation

### Always Validate
- User input from forms
- Query parameters
- Request body data
- File uploads
- URL parameters

### Validation Rules
- Whitelist allowed characters
- Enforce length limits
- Validate data types
- Sanitize before use
- Reject, don't fix, bad input

### Example
```typescript
import { z } from 'zod'

const UserSchema = z.object({
  email: z.string().email().max(254),
  name: z.string().min(1).max(100).regex(/^[a-zA-Z\s]+$/),
  age: z.number().int().min(0).max(150)
})
```

## SQL Injection Prevention

### Always Use
- Parameterized queries
- ORMs with proper escaping
- Prepared statements

### Never Do
```typescript
// ❌ NEVER - SQL Injection vulnerability
const query = `SELECT * FROM users WHERE id = '${userId}'`

// ✅ ALWAYS - Parameterized query
const query = 'SELECT * FROM users WHERE id = $1'
const result = await db.query(query, [userId])
```

## XSS Prevention

### Escape Output
- HTML escape user content
- Use safe templating engines
- Set Content-Security-Policy headers

### Sanitize Input
```typescript
// ❌ NEVER - XSS vulnerability
element.innerHTML = userInput

// ✅ ALWAYS - Safe assignment
element.textContent = userInput

// Or use DOMPurify for HTML
import DOMPurify from 'dompurify'
element.innerHTML = DOMPurify.sanitize(userInput)
```

## Authentication & Authorization

### Password Handling
- Never store plaintext passwords
- Use bcrypt, argon2, or scrypt
- Enforce minimum password strength
- Implement rate limiting on login

### Session Security
- Use secure, httpOnly cookies
- Implement CSRF protection
- Set appropriate session timeouts
- Invalidate sessions on logout

### Authorization
- Check permissions on every request
- Never trust client-side auth state
- Implement principle of least privilege
- Log access attempts

## API Security

### Required Headers
```typescript
// Security headers
res.setHeader('X-Content-Type-Options', 'nosniff')
res.setHeader('X-Frame-Options', 'DENY')
res.setHeader('X-XSS-Protection', '1; mode=block')
res.setHeader('Strict-Transport-Security', 'max-age=31536000')
```

### Rate Limiting
- Implement per-IP/user rate limits
- Use exponential backoff
- Return 429 for exceeded limits

### CORS
- Whitelist specific origins
- Don't use `*` for credentials
- Validate Origin header

## File Handling

### Upload Security
- Validate file types (not just extension)
- Scan for malware
- Limit file sizes
- Use random filenames
- Store outside web root

### Path Traversal Prevention
```typescript
// ❌ NEVER - Path traversal vulnerability
const file = path.join(uploadDir, userFilename)

// ✅ ALWAYS - Validate and sanitize
const safeName = path.basename(userFilename)
const file = path.join(uploadDir, safeName)
```

## Dependency Security

### Best Practices
- Keep dependencies updated
- Run `npm audit` / `pip audit` regularly
- Use lockfiles
- Review dependency changes
- Minimize dependencies

## Logging Security

### DO Log
- Authentication events
- Authorization failures
- Input validation errors
- Security-relevant actions

### DON'T Log
- Passwords (even hashed)
- Session tokens
- API keys
- Personal identifiable information (PII)
- Credit card numbers
