/**
 * Mock implementation for task operations
 *
 * In web mode, attempts to fetch real data from the REST API server.
 * Falls back to static mock data when the API is unavailable.
 */

import type { TaskRecoveryOptions } from '../../../shared/types';
import { fetchTasks } from '../api-client';
import { mockTasks } from './mock-data';

export const taskMock = {
  getTasks: async (projectId: string) => {
    // Try to fetch from REST API first
    const apiTasks = await fetchTasks(projectId);
    if (apiTasks !== null) {
      return {
        success: true,
        data: apiTasks
      };
    }

    // Fallback to static mock data when API is unavailable
    console.warn('[Browser Mock] API unavailable, using static mock data for tasks');
    return {
      success: true,
      data: mockTasks.filter(t => t.projectId === projectId)
    };
  },

  createTask: async (projectId: string, title: string, description: string) => ({
    success: true,
    data: {
      id: `task-${Date.now()}`,
      projectId,
      specId: `00${mockTasks.length + 1}-new-task`,
      title,
      description,
      status: 'backlog' as const,
      subtasks: [],
      logs: [],
      createdAt: new Date(),
      updatedAt: new Date()
    }
  }),

  deleteTask: async () => ({ success: true }),

  updateTask: async (_taskId: string, updates: { title?: string; description?: string }) => ({
    success: true,
    data: {
      id: _taskId,
      projectId: 'mock-project-1',
      specId: '001-updated',
      title: updates.title || 'Updated Task',
      description: updates.description || 'Updated description',
      status: 'backlog' as const,
      subtasks: [],
      logs: [],
      createdAt: new Date(),
      updatedAt: new Date()
    }
  }),

  startTask: () => {
    console.warn('[Browser Mock] startTask called');
  },

  stopTask: () => {
    console.warn('[Browser Mock] stopTask called');
  },

  submitReview: async () => ({ success: true }),

  // Task archive operations
  archiveTasks: async () => ({ success: true, data: true }),
  unarchiveTasks: async () => ({ success: true, data: true }),

  // Task status operations
  updateTaskStatus: async (_taskId: string, _status: string, _options?: { forceCleanup?: boolean }) => ({ success: true }),

  recoverStuckTask: async (taskId: string, options?: TaskRecoveryOptions) => ({
    success: true,
    data: {
      taskId,
      recovered: true,
      newStatus: options?.targetStatus || 'backlog',
      message: '[Browser Mock] Task recovered successfully'
    }
  }),

  checkTaskRunning: async () => ({ success: true, data: false }),

  // Task logs operations
  getTaskLogs: async () => ({
    success: true,
    data: null
  }),

  watchTaskLogs: async () => ({ success: true }),

  unwatchTaskLogs: async () => ({ success: true }),

  // Event Listeners (no-op in browser - returns cleanup function)
  onTaskProgress: () => () => { /* no-op */ },
  onTaskError: () => () => { /* no-op */ },
  onTaskLog: () => () => { /* no-op */ },
  onTaskStatusChange: () => () => { /* no-op */ },
  onTaskExecutionProgress: () => () => { /* no-op */ },
  onTaskLogsChanged: () => () => { /* no-op */ },
  onTaskLogsStream: () => () => { /* no-op */ }
};
