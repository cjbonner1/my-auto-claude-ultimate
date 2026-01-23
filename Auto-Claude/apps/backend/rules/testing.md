---
name: testing
description: Always-on testing rules for writing quality tests that ensure code correctness and maintainability.
---

# Testing Rules

These rules are ALWAYS active for all test code.

## Test Structure

### AAA Pattern (Arrange-Act-Assert)
```typescript
test('calculates total price correctly', () => {
  // Arrange - set up test data
  const items = [
    { price: 10, quantity: 2 },
    { price: 5, quantity: 3 }
  ]

  // Act - execute the code under test
  const total = calculateTotal(items)

  // Assert - verify the results
  expect(total).toBe(35)
})
```

### Test Naming
- Describe what is being tested
- Include expected behavior
- Include conditions if relevant

```typescript
// ✅ GOOD test names
test('returns empty array when no markets match query', () => {})
test('throws error when API key is missing', () => {})
test('calculates discount for premium users', () => {})

// ❌ BAD test names
test('works', () => {})
test('test1', () => {})
test('market test', () => {})
```

## Test Organization

### File Structure
```
src/
├── components/
│   ├── Button.tsx
│   └── Button.test.tsx        # Co-located tests
└── __tests__/                  # Integration tests
    └── api.integration.test.ts
```

### Describe Blocks
```typescript
describe('MarketService', () => {
  describe('searchMarkets', () => {
    it('returns matching markets for valid query', () => {})
    it('returns empty array for no matches', () => {})
    it('throws error for empty query', () => {})
  })

  describe('createMarket', () => {
    it('creates market with valid data', () => {})
    it('validates required fields', () => {})
  })
})
```

## Test Quality

### Each Test Should
- Test ONE thing
- Be independent (no shared state)
- Be deterministic (same result every time)
- Be fast (mock slow dependencies)
- Have clear failure messages

### Avoid
- Testing implementation details
- Excessive mocking
- Flaky tests
- Test interdependencies
- Testing third-party code

## Assertions

### Be Specific
```typescript
// ❌ BAD - too vague
expect(result).toBeTruthy()
expect(users).toBeDefined()

// ✅ GOOD - specific assertions
expect(result).toBe(true)
expect(users).toHaveLength(3)
expect(user.name).toBe('Alice')
```

### Use Appropriate Matchers
```typescript
// Equality
expect(value).toBe(expected)           // Strict equality
expect(obj).toEqual(expected)          // Deep equality

// Arrays
expect(arr).toContain(item)
expect(arr).toHaveLength(3)

// Objects
expect(obj).toHaveProperty('key')
expect(obj).toMatchObject(partial)

// Errors
expect(() => fn()).toThrow()
expect(() => fn()).toThrow('error message')

// Async
await expect(asyncFn()).resolves.toBe(value)
await expect(asyncFn()).rejects.toThrow()
```

## Mocking

### When to Mock
- External APIs
- Database calls
- File system
- Time-dependent code
- Expensive operations

### When NOT to Mock
- Simple utility functions
- The code under test
- Everything (over-mocking)

### Mock Examples
```typescript
// Mock a module
jest.mock('./api', () => ({
  fetchUser: jest.fn()
}))

// Mock implementation
const mockFetch = jest.fn().mockResolvedValue({ id: 1, name: 'Test' })

// Verify mock calls
expect(mockFetch).toHaveBeenCalledWith('user-1')
expect(mockFetch).toHaveBeenCalledTimes(1)
```

## Test Data

### Use Factories
```typescript
// ✅ GOOD - test data factory
function createTestUser(overrides = {}) {
  return {
    id: 'user-1',
    name: 'Test User',
    email: 'test@example.com',
    role: 'user',
    ...overrides
  }
}

// Usage
const adminUser = createTestUser({ role: 'admin' })
```

### Avoid Magic Values
```typescript
// ❌ BAD
expect(result.price).toBe(29.99)

// ✅ GOOD
const EXPECTED_PRICE = 29.99
expect(result.price).toBe(EXPECTED_PRICE)
```

## Test Coverage

### Coverage Goals
- Aim for 80%+ line coverage
- 100% for critical paths
- Don't chase coverage blindly

### What to Cover
- Happy path
- Edge cases
- Error conditions
- Boundary values

### Edge Cases to Test
- Empty inputs
- Null/undefined values
- Maximum/minimum values
- Invalid types
- Concurrent operations

## Integration & E2E Tests

### Integration Tests
- Test component interactions
- Use real (test) database when needed
- Mock external services
- Clean up after tests

### E2E Tests
- Test critical user flows
- Run against staging environment
- Keep tests stable and fast
- Use proper waits, not sleeps

## Async Testing

### Proper Async Handling
```typescript
// ✅ GOOD - proper async test
test('fetches user data', async () => {
  const user = await fetchUser('user-1')
  expect(user.name).toBe('Alice')
})

// ✅ GOOD - testing rejections
test('throws on invalid ID', async () => {
  await expect(fetchUser('invalid')).rejects.toThrow('Not found')
})
```

## Continuous Integration

### CI Requirements
- All tests must pass before merge
- Run tests on every PR
- Include test coverage reports
- Fail builds on coverage drops
