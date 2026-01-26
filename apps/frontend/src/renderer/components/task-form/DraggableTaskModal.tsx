/**
 * DraggableTaskModal - Draggable modal component for task creation/editing
 *
 * Uses react-rnd for drag and resize functionality instead of fixed Radix Dialog.
 * Provides consistent styling matching TaskModalLayout:
 * - Header with title, description, and close button (draggable handle)
 * - Scrollable body content
 * - Footer with action buttons
 *
 * Features:
 * - Draggable by header area only (using dragHandleClassName)
 * - Resizable from edges and corners
 * - Position persisted to localStorage
 * - Stays within window bounds
 * - No overlay to allow interaction with background
 */
import { useState, useEffect, useCallback, useRef } from 'react';
import { Rnd } from 'react-rnd';
import { useTranslation } from 'react-i18next';
import { X, GripHorizontal } from 'lucide-react';
import { Button } from '../ui/button';
import { ScrollArea } from '../ui/scroll-area';
import { cn } from '../../lib/utils';
import type { ReactNode } from 'react';

interface DraggableTaskModalProps {
  /** Whether the modal is open */
  open: boolean;
  /** Callback when open state changes */
  onOpenChange: (open: boolean) => void;
  /** Modal title */
  title: string;
  /** Modal description */
  description?: string;
  /** Main content of the modal */
  children: ReactNode;
  /** Footer content (action buttons) */
  footer: ReactNode;
  /** Optional sidebar content (e.g., file explorer) */
  sidebar?: ReactNode;
  /** Whether sidebar is visible */
  sidebarOpen?: boolean;
  /** Whether the modal is in a loading/disabled state */
  disabled?: boolean;
  /** Storage key for persisting position (defaults to 'draggable-task-modal') */
  storageKey?: string;
}

interface ModalPosition {
  x: number;
  y: number;
  width: number;
  height: number;
}

const DEFAULT_WIDTH = 1024;
const DEFAULT_HEIGHT = 700;
const MIN_WIDTH = 600;
const MIN_HEIGHT = 400;
const DRAG_HANDLE_CLASS = 'draggable-modal-handle';

/**
 * Get initial position centered in viewport
 */
function getDefaultPosition(): ModalPosition {
  if (typeof window === 'undefined') {
    return { x: 100, y: 50, width: DEFAULT_WIDTH, height: DEFAULT_HEIGHT };
  }
  return {
    x: Math.max(0, (window.innerWidth - DEFAULT_WIDTH) / 2),
    y: 50, // Small offset from top like TaskModalLayout
    width: DEFAULT_WIDTH,
    height: Math.min(DEFAULT_HEIGHT, window.innerHeight - 100)
  };
}

/**
 * Load position from localStorage
 */
function loadPosition(storageKey: string): ModalPosition | null {
  if (typeof window === 'undefined') return null;
  try {
    const stored = localStorage.getItem(storageKey);
    if (stored) {
      const position = JSON.parse(stored) as ModalPosition;
      // Validate the position is still within current viewport
      if (
        position.x >= 0 &&
        position.y >= 0 &&
        position.x + position.width <= window.innerWidth + 100 &&
        position.y + position.height <= window.innerHeight + 100
      ) {
        return position;
      }
    }
  } catch {
    // Ignore parse errors
  }
  return null;
}

/**
 * Save position to localStorage
 */
function savePosition(storageKey: string, position: ModalPosition): void {
  if (typeof window === 'undefined') return;
  try {
    localStorage.setItem(storageKey, JSON.stringify(position));
  } catch {
    // Ignore storage errors
  }
}

export function DraggableTaskModal({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  sidebar,
  sidebarOpen = false,
  disabled = false,
  storageKey = 'draggable-task-modal-position'
}: DraggableTaskModalProps) {
  const { t } = useTranslation('common');
  const [position, setPosition] = useState<ModalPosition>(() => {
    return loadPosition(storageKey) || getDefaultPosition();
  });
  const [isVisible, setIsVisible] = useState(false);
  const rndRef = useRef<Rnd | null>(null);

  // Handle open state changes with animation
  useEffect(() => {
    if (open) {
      // Reset position if it's off-screen
      const savedPosition = loadPosition(storageKey);
      if (savedPosition) {
        setPosition(savedPosition);
      } else {
        setPosition(getDefaultPosition());
      }
      // Small delay to trigger animation
      requestAnimationFrame(() => setIsVisible(true));
    } else {
      setIsVisible(false);
    }
  }, [open, storageKey]);

  const handleClose = useCallback(() => {
    if (!disabled) {
      onOpenChange(false);
    }
  }, [disabled, onOpenChange]);

  const handleDragStop = useCallback(
    (_e: unknown, d: { x: number; y: number }) => {
      const newPosition = { ...position, x: d.x, y: d.y };
      setPosition(newPosition);
      savePosition(storageKey, newPosition);
    },
    [position, storageKey]
  );

  const handleResizeStop = useCallback(
    (
      _e: unknown,
      _direction: unknown,
      ref: HTMLElement,
      _delta: unknown,
      pos: { x: number; y: number }
    ) => {
      const newPosition = {
        x: pos.x,
        y: pos.y,
        width: ref.offsetWidth,
        height: ref.offsetHeight
      };
      setPosition(newPosition);
      savePosition(storageKey, newPosition);
    },
    [storageKey]
  );

  // Handle escape key to close
  useEffect(() => {
    if (!open) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !disabled) {
        onOpenChange(false);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open, disabled, onOpenChange]);

  if (!open) return null;

  return (
    <>
      {/* Semi-transparent backdrop - clicking closes modal */}
      <div
        className={cn(
          'fixed inset-0 z-40 bg-black/40 transition-opacity duration-200',
          isVisible ? 'opacity-100' : 'opacity-0'
        )}
        onClick={handleClose}
        aria-hidden="true"
      />

      {/* Draggable modal */}
      <Rnd
        ref={rndRef}
        default={position}
        position={{ x: position.x, y: position.y }}
        size={{ width: position.width, height: position.height }}
        minWidth={MIN_WIDTH}
        minHeight={MIN_HEIGHT}
        bounds="window"
        dragHandleClassName={DRAG_HANDLE_CLASS}
        enableResizing={{
          top: true,
          right: true,
          bottom: true,
          left: true,
          topRight: true,
          bottomRight: true,
          bottomLeft: true,
          topLeft: true
        }}
        onDragStop={handleDragStop}
        onResizeStop={handleResizeStop}
        className={cn(
          'fixed z-50 transition-all duration-200',
          isVisible ? 'opacity-100 scale-100' : 'opacity-0 scale-95'
        )}
        style={{
          display: 'flex',
          flexDirection: 'column'
        }}
      >
        <div
          className={cn(
            'flex flex-col h-full w-full',
            'bg-card border border-border rounded-xl',
            'shadow-2xl overflow-hidden'
          )}
        >
          <div className="flex h-full min-h-0 overflow-hidden">
            {/* Main content area */}
            <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">
              {/* Header - Draggable handle */}
              <div
                className={cn(
                  DRAG_HANDLE_CLASS,
                  'px-6 py-5 border-b border-border shrink-0',
                  'cursor-move select-none'
                )}
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <GripHorizontal className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                      <h2 className="text-xl font-semibold leading-tight text-foreground">
                        {title}
                      </h2>
                    </div>
                    {description && (
                      <p className="mt-1.5 text-sm text-muted-foreground ml-6">
                        {description}
                      </p>
                    )}
                  </div>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="hover:bg-muted transition-colors shrink-0"
                    disabled={disabled}
                    onClick={handleClose}
                  >
                    <X className="h-5 w-5" />
                    <span className="sr-only">{t('buttons.close')}</span>
                  </Button>
                </div>
              </div>

              {/* Scrollable body */}
              <ScrollArea className="flex-1 min-h-0">
                <div className="p-6">{children}</div>
              </ScrollArea>

              {/* Footer */}
              <div className="px-6 py-4 border-t border-border shrink-0 bg-muted/30">
                {footer}
              </div>
            </div>

            {/* Optional sidebar */}
            {sidebar && sidebarOpen && (
              <div className="w-80 border-l border-border flex-shrink-0 overflow-hidden">
                {sidebar}
              </div>
            )}
          </div>
        </div>
      </Rnd>
    </>
  );
}
