/**
 * API Client for Web Mode
 *
 * Provides fetch wrapper functions to call the REST API server
 * when running in web mode (npm run dev:web). Falls back to null/empty
 * data when the API is unavailable, allowing the browser mock to use
 * static mock data instead.
 *
 * Endpoints:
 * - GET /api/projects - List all projects
 * - GET /api/projects/:id - Get single project
 * - GET /api/projects/:id/tasks - Get tasks for a project
 * - GET /api/github/connection/:projectId - Check GitHub connection status
 * - GET /api/github/repositories/:projectId - Get user's GitHub repositories
 * - GET /api/health - Health check
 */

import type { Project } from '../../shared/types/project';
import type { Task } from '../../shared/types/task';
import type { GitHubSyncStatus, GitHubRepository } from '../../shared/types/integrations';
import type { IPCResult } from '../../shared/types/common';

// API configuration
const DEFAULT_API_BASE_URL = 'http://localhost:3030';
const API_PREFIX = '/api';

// Allow API_BASE_URL to be set on window for testing
interface WindowWithApiConfig {
  API_BASE_URL?: string;
}

/**
 * Get the API base URL from window config or use default
 */
function getApiBaseUrl(): string {
  // Check for window override (useful for testing)
  if (typeof window !== 'undefined') {
    const win = window as unknown as WindowWithApiConfig;
    if (win.API_BASE_URL) {
      return win.API_BASE_URL;
    }
  }
  return DEFAULT_API_BASE_URL;
}

/**
 * Build full API URL for an endpoint
 */
function buildUrl(endpoint: string): string {
  return `${getApiBaseUrl()}${API_PREFIX}${endpoint}`;
}

/**
 * Generic fetch wrapper with error handling
 * Returns null on error to allow fallback to mock data
 */
async function apiFetch<T>(endpoint: string): Promise<IPCResult<T> | null> {
  try {
    const response = await fetch(buildUrl(endpoint), {
      method: 'GET',
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json'
      }
    });

    if (!response.ok) {
      // Log non-200 responses but don't throw
      console.warn(`[API Client] HTTP ${response.status} from ${endpoint}`);
      return null;
    }

    const result = await response.json() as IPCResult<T>;
    return result;
  } catch {
    // Network error or API unavailable - this is expected when Electron isn't running
    console.warn('[API Client] API unavailable, falling back to mock data');
    return null;
  }
}

/**
 * Check if the API server is available
 * Useful for determining whether to use API or mock data
 */
export async function checkApiHealth(): Promise<boolean> {
  try {
    const response = await fetch(buildUrl('/health'), {
      method: 'GET',
      headers: { 'Accept': 'application/json' }
    });
    return response.ok;
  } catch {
    return false;
  }
}

/**
 * Fetch all projects from the API
 * Returns null if API is unavailable (caller should fall back to mock data)
 */
export async function fetchProjects(): Promise<Project[] | null> {
  const result = await apiFetch<Project[]>('/projects');
  if (result?.success && result.data) {
    // Parse date strings back to Date objects
    return result.data.map(parseProjectDates);
  }
  return null;
}

/**
 * Fetch a single project by ID
 * Returns null if API is unavailable or project not found
 */
export async function fetchProject(projectId: string): Promise<Project | null> {
  const result = await apiFetch<Project>(`/projects/${encodeURIComponent(projectId)}`);
  if (result?.success && result.data) {
    return parseProjectDates(result.data);
  }
  return null;
}

/**
 * Fetch tasks for a project
 * Returns null if API is unavailable or project not found
 */
export async function fetchTasks(projectId: string): Promise<Task[] | null> {
  const result = await apiFetch<Task[]>(`/projects/${encodeURIComponent(projectId)}/tasks`);
  if (result?.success && result.data) {
    // Parse date strings back to Date objects
    return result.data.map(parseTaskDates);
  }
  return null;
}

/**
 * Check GitHub connection status for a project
 * Returns null if API is unavailable or project not found
 */
export async function checkGitHubConnection(projectId: string): Promise<GitHubSyncStatus | null> {
  const result = await apiFetch<GitHubSyncStatus>(`/github/connection/${encodeURIComponent(projectId)}`);
  if (result?.success && result.data) {
    return result.data;
  }
  return null;
}

/**
 * Fetch GitHub repositories for a project
 * Returns null if API is unavailable or project not found
 */
export async function fetchGitHubRepositories(projectId: string): Promise<GitHubRepository[] | null> {
  const result = await apiFetch<GitHubRepository[]>(`/github/repositories/${encodeURIComponent(projectId)}`);
  if (result?.success && result.data) {
    return result.data;
  }
  return null;
}

// ============================================
// Date Parsing Helpers
// ============================================

/**
 * Parse ISO date strings back to Date objects for Project
 */
function parseProjectDates(project: Project): Project {
  return {
    ...project,
    createdAt: new Date(project.createdAt),
    updatedAt: new Date(project.updatedAt)
  };
}

/**
 * Parse ISO date strings back to Date objects for Task
 */
function parseTaskDates(task: Task): Task {
  return {
    ...task,
    createdAt: new Date(task.createdAt),
    updatedAt: new Date(task.updatedAt),
    qaReport: task.qaReport ? {
      ...task.qaReport,
      timestamp: new Date(task.qaReport.timestamp)
    } : undefined,
    executionProgress: task.executionProgress ? {
      ...task.executionProgress,
      startedAt: task.executionProgress.startedAt
        ? new Date(task.executionProgress.startedAt)
        : undefined
    } : undefined
  };
}
