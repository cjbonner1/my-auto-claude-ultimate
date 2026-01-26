---
name: coding-style
description: Always-on coding style rules that apply to all generated code regardless of language or context.
---

# Coding Style Rules

These rules are ALWAYS active and must be followed in all code generation.

## Formatting

### Indentation
- Use consistent indentation (spaces or tabs as per project config)
- Indent nested blocks properly
- Align related code elements where it improves readability

### Line Length
- Keep lines under 100 characters when possible
- Break long statements at logical points
- Use line continuations appropriately for the language

### Whitespace
- Use blank lines to separate logical sections
- No trailing whitespace
- Single blank line at end of files

## Naming Conventions

### General Rules
- Use descriptive, meaningful names
- Avoid abbreviations unless widely understood
- Names should reveal intent

### Variables
- Use camelCase for variables in JS/TS/Python
- Use SCREAMING_SNAKE_CASE for constants
- Boolean variables should be prefixed: `is`, `has`, `can`, `should`

### Functions/Methods
- Use verb-noun pattern: `fetchUser`, `calculateTotal`, `validateInput`
- Keep function names concise but descriptive
- Async functions may use `async` suffix in some contexts

### Classes/Types
- Use PascalCase for classes, interfaces, types, enums
- Interface names should not use `I` prefix (use descriptive names)
- Type names should describe what they represent

## Code Structure

### Functions
- Single responsibility: one function does one thing
- Keep functions small (under 30 lines when possible)
- Extract helper functions for complex logic
- Place most important code at the top

### Imports
- Group imports logically (external, internal, relative)
- Sort imports alphabetically within groups
- Remove unused imports

### Comments
- Explain WHY, not WHAT
- Update comments when code changes
- Use JSDoc/docstrings for public APIs
- Avoid obvious comments

## Error Handling

### Always Handle Errors
- Never ignore errors silently
- Provide meaningful error messages
- Log errors with context
- Fail fast and explicitly

### Exception Best Practices
- Use specific exception types
- Include relevant data in errors
- Clean up resources in finally blocks
- Re-throw with additional context when appropriate

## Code Quality

### Avoid
- Magic numbers (use named constants)
- Deep nesting (use early returns)
- Long parameter lists (use objects)
- Duplicate code (extract functions)
- Global state (use dependency injection)

### Prefer
- Immutable data structures
- Pure functions where possible
- Explicit over implicit
- Composition over inheritance
- Small, focused modules
