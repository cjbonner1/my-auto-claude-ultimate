/**
 * REST API Server for Web Mode
 *
 * Exposes ProjectStore data and GitHub utilities via HTTP endpoints,
 * allowing the web UI to access the same data as the Electron app.
 *
 * Endpoints:
 * - GET /api/projects - List all projects
 * - GET /api/projects/:id - Get single project
 * - GET /api/projects/:id/tasks - Get tasks for a project
 * - GET /api/github/connection/:projectId - Check GitHub connection status
 * - GET /api/github/repositories/:projectId - Get user's GitHub repositories
 */

import express, { Request, Response, NextFunction } from 'express';
import cors from 'cors';
import type { Server } from 'http';
import { projectStore } from './project-store';
import { getGitHubConfig, githubFetch, normalizeRepoReference } from './ipc-handlers/github/utils';
import type { IPCResult, GitHubSyncStatus, GitHubRepository } from '../shared/types';

// Server configuration
const DEFAULT_PORT = 3030;
const API_PREFIX = '/api';

// HTTP server instance (for cleanup)
let server: Server | null = null;

/**
 * JSON serializer for Date objects
 * Ensures dates are serialized as ISO strings in responses
 */
function serializeResponse<T>(data: T): T {
  return JSON.parse(JSON.stringify(data, (_, value) => {
    if (value instanceof Date) {
      return value.toISOString();
    }
    return value;
  }));
}

/**
 * Express request logger middleware
 * Logs incoming requests in development mode
 */
function requestLogger(req: Request, _res: Response, next: NextFunction): void {
  console.log(`[API] ${req.method} ${req.path}`);
  next();
}

/**
 * Express error handler middleware
 * Catches unhandled errors and returns consistent error responses
 */
function errorHandler(err: Error, _req: Request, res: Response, _next: NextFunction): void {
  console.error('[API] Error:', err.message);
  res.status(500).json({
    success: false,
    error: err.message || 'Internal server error'
  } satisfies IPCResult);
}

/**
 * Create and configure the Express application
 */
function createApp(): express.Application {
  const app = express();

  // CORS configuration - allow requests from Vite dev server
  app.use(cors({
    origin: ['http://localhost:5173', 'http://127.0.0.1:5173'],
    methods: ['GET', 'OPTIONS'],
    allowedHeaders: ['Content-Type', 'Accept'],
    credentials: false
  }));

  // Parse JSON bodies (for future POST endpoints if needed)
  app.use(express.json());

  // Request logging
  app.use(requestLogger);

  // =========================================================================
  // Project Endpoints
  // =========================================================================

  /**
   * GET /api/projects
   * Returns all projects from the ProjectStore
   */
  app.get(`${API_PREFIX}/projects`, (_req: Request, res: Response) => {
    try {
      const projects = projectStore.getProjects();
      res.json({
        success: true,
        data: serializeResponse(projects)
      } satisfies IPCResult);
    } catch (error) {
      res.status(500).json({
        success: false,
        error: error instanceof Error ? error.message : 'Failed to fetch projects'
      } satisfies IPCResult);
    }
  });

  /**
   * GET /api/projects/:id
   * Returns a single project by ID
   */
  app.get(`${API_PREFIX}/projects/:id`, (req: Request, res: Response) => {
    try {
      const projectId = req.params.id as string;
      const project = projectStore.getProject(projectId);
      if (!project) {
        res.status(404).json({
          success: false,
          error: 'Project not found'
        } satisfies IPCResult);
        return;
      }
      res.json({
        success: true,
        data: serializeResponse(project)
      } satisfies IPCResult);
    } catch (error) {
      res.status(500).json({
        success: false,
        error: error instanceof Error ? error.message : 'Failed to fetch project'
      } satisfies IPCResult);
    }
  });

  /**
   * GET /api/projects/:id/tasks
   * Returns tasks for a specific project
   */
  app.get(`${API_PREFIX}/projects/:id/tasks`, (req: Request, res: Response) => {
    try {
      const projectId = req.params.id as string;
      // Verify project exists first
      const project = projectStore.getProject(projectId);
      if (!project) {
        res.status(404).json({
          success: false,
          error: 'Project not found'
        } satisfies IPCResult);
        return;
      }

      const tasks = projectStore.getTasks(projectId);
      res.json({
        success: true,
        data: serializeResponse(tasks)
      } satisfies IPCResult);
    } catch (error) {
      res.status(500).json({
        success: false,
        error: error instanceof Error ? error.message : 'Failed to fetch tasks'
      } satisfies IPCResult);
    }
  });

  // =========================================================================
  // GitHub Endpoints
  // =========================================================================

  /**
   * GET /api/github/connection/:projectId
   * Check GitHub connection status for a project
   */
  app.get(`${API_PREFIX}/github/connection/:projectId`, async (req: Request, res: Response) => {
    try {
      const projectId = req.params.projectId as string;
      const project = projectStore.getProject(projectId);
      if (!project) {
        res.status(404).json({
          success: false,
          error: 'Project not found'
        } satisfies IPCResult);
        return;
      }

      const config = getGitHubConfig(project);
      if (!config) {
        res.json({
          success: true,
          data: {
            connected: false,
            error: 'No GitHub token or repository configured'
          } satisfies GitHubSyncStatus
        } satisfies IPCResult);
        return;
      }

      // Normalize repo reference (handles full URLs, git URLs, etc.)
      const normalizedRepo = normalizeRepoReference(config.repo);
      if (!normalizedRepo) {
        res.json({
          success: true,
          data: {
            connected: false,
            error: 'Invalid repository format. Use owner/repo or GitHub URL.'
          } satisfies GitHubSyncStatus
        } satisfies IPCResult);
        return;
      }

      // Fetch repo info
      const repoData = await githubFetch(
        config.token,
        `/repos/${normalizedRepo}`
      ) as { full_name: string; description?: string };

      // Count open issues
      const issuesData = await githubFetch(
        config.token,
        `/repos/${normalizedRepo}/issues?state=open&per_page=1`
      ) as unknown[];

      const openCount = Array.isArray(issuesData) ? issuesData.length : 0;

      res.json({
        success: true,
        data: {
          connected: true,
          repoFullName: repoData.full_name,
          repoDescription: repoData.description,
          issueCount: openCount,
          lastSyncedAt: new Date().toISOString()
        } satisfies GitHubSyncStatus
      } satisfies IPCResult);
    } catch (error) {
      // Return connected: false on GitHub API errors (not a server error)
      res.json({
        success: true,
        data: {
          connected: false,
          error: error instanceof Error ? error.message : 'Failed to connect to GitHub'
        } satisfies GitHubSyncStatus
      } satisfies IPCResult);
    }
  });

  /**
   * GET /api/github/repositories/:projectId
   * Get list of GitHub repositories for the authenticated user
   */
  app.get(`${API_PREFIX}/github/repositories/:projectId`, async (req: Request, res: Response) => {
    try {
      const projectId = req.params.projectId as string;
      const project = projectStore.getProject(projectId);
      if (!project) {
        res.status(404).json({
          success: false,
          error: 'Project not found'
        } satisfies IPCResult);
        return;
      }

      const config = getGitHubConfig(project);
      if (!config) {
        res.status(400).json({
          success: false,
          error: 'No GitHub token configured'
        } satisfies IPCResult);
        return;
      }

      // Fetch user's personal + organization repos
      interface GitHubAPIRepository {
        id: number;
        name: string;
        full_name: string;
        description: string | null;
        html_url: string;
        default_branch: string;
        private: boolean;
        owner: {
          login: string;
          avatar_url: string;
        };
      }

      const repos = await githubFetch(
        config.token,
        '/user/repos?per_page=100&sort=updated&affiliation=owner,collaborator,organization_member'
      ) as GitHubAPIRepository[];

      const result: GitHubRepository[] = repos.map(repo => ({
        id: repo.id,
        name: repo.name,
        fullName: repo.full_name,
        description: repo.description ?? undefined,
        url: repo.html_url,
        defaultBranch: repo.default_branch,
        private: repo.private,
        owner: {
          login: repo.owner.login,
          avatarUrl: repo.owner.avatar_url
        }
      }));

      res.json({
        success: true,
        data: result
      } satisfies IPCResult);
    } catch (error) {
      res.status(500).json({
        success: false,
        error: error instanceof Error ? error.message : 'Failed to fetch repositories'
      } satisfies IPCResult);
    }
  });

  // =========================================================================
  // Health Check
  // =========================================================================

  /**
   * GET /api/health
   * Simple health check endpoint
   */
  app.get(`${API_PREFIX}/health`, (_req: Request, res: Response) => {
    res.json({
      success: true,
      data: {
        status: 'ok',
        timestamp: new Date().toISOString()
      }
    } satisfies IPCResult);
  });

  // Error handler (must be last)
  app.use(errorHandler);

  return app;
}

/**
 * Check if a port is available
 */
function checkPortAvailable(port: number): Promise<boolean> {
  return new Promise((resolve) => {
    const net = require('net');
    const tester = net.createServer()
      .once('error', () => resolve(false))
      .once('listening', () => {
        tester.close(() => resolve(true));
      })
      .listen(port);
  });
}

/**
 * Start the REST API server
 *
 * @param port - Port to listen on (default: 3030, or API_PORT env var)
 * @returns Promise that resolves when server is started, or rejects on error
 */
export async function startApiServer(port?: number): Promise<void> {
  const serverPort = port ?? (parseInt(process.env.API_PORT || '', 10) || DEFAULT_PORT);

  // Check if port is available
  const isAvailable = await checkPortAvailable(serverPort);
  if (!isAvailable) {
    console.warn(`[API] Port ${serverPort} is already in use. API server disabled.`);
    console.warn('[API] Electron IPC will continue to work normally.');
    return;
  }

  const app = createApp();

  return new Promise((resolve, reject) => {
    try {
      server = app.listen(serverPort, () => {
        console.log(`[API] REST API server started on http://localhost:${serverPort}`);
        console.log(`[API] Endpoints available:`);
        console.log(`[API]   GET /api/projects`);
        console.log(`[API]   GET /api/projects/:id`);
        console.log(`[API]   GET /api/projects/:id/tasks`);
        console.log(`[API]   GET /api/github/connection/:projectId`);
        console.log(`[API]   GET /api/github/repositories/:projectId`);
        console.log(`[API]   GET /api/health`);
        resolve();
      });

      server.on('error', (error: NodeJS.ErrnoException) => {
        if (error.code === 'EADDRINUSE') {
          console.warn(`[API] Port ${serverPort} is already in use. API server disabled.`);
          resolve(); // Don't fail Electron startup
        } else {
          console.error('[API] Failed to start server:', error.message);
          reject(error);
        }
      });
    } catch (error) {
      console.error('[API] Error starting server:', error);
      reject(error);
    }
  });
}

/**
 * Stop the REST API server
 * Call this during app shutdown for graceful cleanup
 */
export function stopApiServer(): Promise<void> {
  return new Promise((resolve) => {
    if (server) {
      server.close(() => {
        console.log('[API] REST API server stopped');
        server = null;
        resolve();
      });
    } else {
      resolve();
    }
  });
}
