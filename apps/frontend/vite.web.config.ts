import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { resolve } from 'path';

/**
 * Standalone Vite configuration for web browser development mode.
 *
 * This config mirrors the renderer section from electron.vite.config.ts,
 * enabling development of the React UI in a standard web browser without
 * the Electron wrapper. The existing browser-mock system handles all
 * Electron API calls automatically.
 *
 * Usage: npm run dev:web
 */

/**
 * Sentry configuration embedded at build time.
 *
 * In CI builds, these come from GitHub secrets.
 * In local development, these come from apps/frontend/.env (loaded by dotenv).
 *
 * The `define` option replaces these values at build time, so they're
 * embedded in the bundle and available at runtime.
 */
const sentryDefines = {
  '__SENTRY_DSN__': JSON.stringify(process.env.SENTRY_DSN || ''),
  '__SENTRY_TRACES_SAMPLE_RATE__': JSON.stringify(process.env.SENTRY_TRACES_SAMPLE_RATE || '0.1'),
  '__SENTRY_PROFILES_SAMPLE_RATE__': JSON.stringify(process.env.SENTRY_PROFILES_SAMPLE_RATE || '0.1'),
};

export default defineConfig({
  define: sentryDefines,
  root: resolve(__dirname, 'src/renderer'),
  build: {
    rollupOptions: {
      input: {
        index: resolve(__dirname, 'src/renderer/index.html')
      }
    },
    outDir: resolve(__dirname, 'dist-web')
  },
  plugins: [react()],
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src/renderer'),
      '@shared': resolve(__dirname, 'src/shared'),
      '@features': resolve(__dirname, 'src/renderer/features'),
      '@components': resolve(__dirname, 'src/renderer/shared/components'),
      '@hooks': resolve(__dirname, 'src/renderer/shared/hooks'),
      '@lib': resolve(__dirname, 'src/renderer/shared/lib')
    }
  },
  server: {
    port: 5173,
    open: true,
    watch: {
      // Ignore directories to prevent HMR conflicts during merge operations
      // Using absolute paths and broader patterns
      ignored: [
        '**/node_modules/**',
        '**/.git/**',
        '**/.worktrees/**',
        '**/.auto-claude/**',
        '**/out/**',
        // Ignore the parent autonomous-coding directory's worktrees
        resolve(__dirname, '../.worktrees/**'),
        resolve(__dirname, '../.auto-claude/**'),
      ]
    }
  }
});
