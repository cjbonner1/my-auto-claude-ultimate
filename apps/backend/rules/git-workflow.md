---
name: git-workflow
description: Always-on Git workflow rules for commits, branches, and version control best practices.
---

# Git Workflow Rules

These rules are ALWAYS active for all Git operations.

## Commit Messages

### Format
```
<type>(<scope>): <subject>

<body>

<footer>
```

### Types
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation only
- `style`: Formatting, no code change
- `refactor`: Code restructure without behavior change
- `test`: Adding or updating tests
- `chore`: Build process, tooling, dependencies

### Subject Line
- Max 50 characters
- Imperative mood: "Add feature" not "Added feature"
- No period at end
- Capitalize first letter

### Body
- Explain WHAT and WHY, not HOW
- Wrap at 72 characters
- Blank line between subject and body
- Reference issues when applicable

### Examples
```
feat(auth): add OAuth login support

Implement OAuth 2.0 flow for GitHub and Google providers.
This enables SSO for enterprise customers.

Closes #123
```

```
fix(api): handle null response in market fetch

The API was returning null for deleted markets, causing
a crash in the frontend. Now returns 404 instead.

Fixes #456
```

## Branching

### Branch Naming
- Feature: `feature/<ticket-id>-brief-description`
- Bug fix: `fix/<ticket-id>-brief-description`
- Hotfix: `hotfix/<ticket-id>-brief-description`
- Release: `release/v<version>`

### Branch Rules
- Keep branches short-lived
- Branch from latest main/develop
- Delete branches after merge
- Rebase before merging to avoid messy history

## Pull Requests

### Before Creating PR
- Ensure all tests pass
- Run linter and fix issues
- Rebase on latest target branch
- Self-review your changes

### PR Description
- Clear title summarizing changes
- Description of what and why
- Testing instructions
- Screenshots for UI changes
- Link to related issues

### Review Process
- Address all review comments
- Request re-review after changes
- Squash commits if requested
- Don't merge your own PR (when possible)

## Best Practices

### DO
- Commit early and often
- Write meaningful commit messages
- Keep commits atomic (one logical change)
- Sign commits when required
- Use `.gitignore` appropriately

### DON'T
- Commit secrets or credentials
- Force push to shared branches
- Commit generated files
- Use `git add .` blindly
- Rewrite public history

## Conflict Resolution

### Steps
1. Fetch latest changes from remote
2. Rebase your branch on target
3. Resolve conflicts carefully
4. Test after resolution
5. Continue rebase or merge

### Tips
- Use a merge tool for complex conflicts
- Understand both sides before resolving
- Keep the most current correct logic
- Run tests after every conflict resolution
