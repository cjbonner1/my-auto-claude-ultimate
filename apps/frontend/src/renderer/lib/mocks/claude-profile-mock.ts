/**
 * Mock implementation for Claude profile management operations
 */

export const claudeProfileMock = {
  getClaudeProfiles: async () => ({
    success: true,
    data: {
      profiles: [],
      activeProfileId: 'default'
    }
  }),

  saveClaudeProfile: async (profile: { id: string; name: string; oauthToken?: string; email?: string; isDefault?: boolean; createdAt?: Date }) => ({
    success: true,
    data: {
      id: profile.id,
      name: profile.name,
      oauthToken: profile.oauthToken,
      email: profile.email,
      isDefault: profile.isDefault ?? false,
      createdAt: profile.createdAt ?? new Date(),
    }
  }),

  deleteClaudeProfile: async () => ({ success: true }),

  renameClaudeProfile: async () => ({ success: true }),

  setActiveClaudeProfile: async () => ({ success: true }),

  switchClaudeProfile: async () => ({ success: true }),

  initializeClaudeProfile: async () => ({ success: true }),

  setClaudeProfileToken: async () => ({ success: true }),

  getAutoSwitchSettings: async () => ({
    success: true,
    data: {
      enabled: false,
      proactiveSwapEnabled: false,
      sessionThreshold: 95,
      weeklyThreshold: 99,
      autoSwitchOnRateLimit: false,
      usageCheckInterval: 30000
    }
  }),

  updateAutoSwitchSettings: async () => ({ success: true }),

  fetchClaudeUsage: async () => ({ success: true }),

  getBestAvailableProfile: async () => ({
    success: true,
    data: null
  }),

  onSDKRateLimit: () => () => {},

  onAuthFailure: () => () => {},

  retryWithProfile: async () => ({ success: true }),

  // Usage Monitoring (Proactive Account Switching)
  // Provide sample usage data for browser development mode
  requestUsageUpdate: async () => ({
    success: true,
    data: {
      sessionPercent: 42,
      weeklyPercent: 28,
      sessionResetTime: undefined,
      weeklyResetTime: undefined,
      sessionResetTimestamp: new Date(Date.now() + 3 * 60 * 60 * 1000).toISOString(), // 3 hours from now
      weeklyResetTimestamp: new Date(Date.now() + 5 * 24 * 60 * 60 * 1000).toISOString(), // 5 days from now
      profileId: 'default',
      profileName: 'Default Profile',
      profileEmail: 'developer@example.com',
      fetchedAt: new Date(),
      limitType: 'session' as const,
      usageWindows: {
        sessionWindowLabel: '5-hour',
        weeklyWindowLabel: '7-day'
      },
      sessionUsageValue: 4200,
      sessionUsageLimit: 10000,
      weeklyUsageValue: 28000,
      weeklyUsageLimit: 100000
    }
  }),

  onUsageUpdated: () => () => {},

  onProactiveSwapNotification: () => () => {},

  // Returns terminal config for embedded authentication
  authenticateClaudeProfile: async (profileId: string) => ({
    success: true,
    data: { terminalId: `claude-login-${profileId}-${Date.now()}`, configDir: '/mock/config' }
  }),

  verifyClaudeProfileAuth: async (_profileId: string) => ({
    success: true,
    data: { authenticated: false, email: undefined }
  })
};
