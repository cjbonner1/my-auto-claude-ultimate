/**
 * TaskCreationWizard - Multi-step wizard for creating new tasks
 *
 * This component manages the state for task creation including:
 * - Basic task info (title, description)
 * - Classification (category, priority, complexity, impact)
 * - Agent configuration (model, thinking level)
 * - Focus Mode and YOLO Mode settings
 * - Draft persistence for auto-saving form state
 */

import { useCallback, useEffect, useState } from 'react';
import type {
  ImageAttachment,
  ModelType,
  ReferencedFile,
  TaskCategory,
  TaskComplexity,
  TaskDraft,
  TaskImpact,
  TaskPriority,
  YoloMode,
} from '@shared/types/task';
import type { ThinkingLevel, PhaseModelConfig, PhaseThinkingConfig } from '@shared/types/settings';

// Draft storage key prefix
const DRAFT_STORAGE_KEY = 'task-creation-draft';

/**
 * Default draft state for new task creation
 */
const getDefaultDraft = (projectId: string): TaskDraft => ({
  projectId,
  title: '',
  description: '',
  category: '',
  priority: '',
  complexity: '',
  impact: '',
  profileId: undefined,
  model: '',
  thinkingLevel: '',
  phaseModels: undefined,
  phaseThinking: undefined,
  images: [],
  referencedFiles: [],
  requireReviewBeforeCoding: false,
  focusMode: false,
  yoloMode: 'standard',
  savedAt: new Date(),
});

/**
 * Load draft from local storage
 */
const loadDraft = (projectId: string): TaskDraft | null => {
  try {
    const key = `${DRAFT_STORAGE_KEY}-${projectId}`;
    const stored = localStorage.getItem(key);
    if (stored) {
      const draft = JSON.parse(stored) as TaskDraft;
      // Convert savedAt back to Date object
      draft.savedAt = new Date(draft.savedAt);
      return draft;
    }
  } catch (error) {
    // Silently fail - draft will be reset
  }
  return null;
};

/**
 * Save draft to local storage
 */
const saveDraft = (draft: TaskDraft): void => {
  try {
    const key = `${DRAFT_STORAGE_KEY}-${draft.projectId}`;
    localStorage.setItem(key, JSON.stringify(draft));
  } catch (error) {
    // Silently fail - storage might be full
  }
};

/**
 * Clear draft from local storage
 */
const clearDraft = (projectId: string): void => {
  try {
    const key = `${DRAFT_STORAGE_KEY}-${projectId}`;
    localStorage.removeItem(key);
  } catch (error) {
    // Silently fail
  }
};

/**
 * Props for TaskCreationWizard component
 */
export interface TaskCreationWizardProps {
  projectId: string;
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (draft: TaskDraft) => Promise<void>;
  disabled?: boolean;
}

/**
 * Hook for managing task creation wizard state with draft persistence
 */
export function useTaskCreationWizard(projectId: string) {
  // Initialize draft state - load from storage or use defaults
  const [draft, setDraft] = useState<TaskDraft>(() => {
    const stored = loadDraft(projectId);
    return stored || getDefaultDraft(projectId);
  });

  // Auto-save draft when it changes
  useEffect(() => {
    saveDraft(draft);
  }, [draft]);

  // Update draft fields
  const updateDraft = useCallback(<K extends keyof TaskDraft>(
    field: K,
    value: TaskDraft[K]
  ) => {
    setDraft((prev) => ({
      ...prev,
      [field]: value,
      savedAt: new Date(),
    }));
  }, []);

  // Reset draft to defaults
  const resetDraft = useCallback(() => {
    clearDraft(projectId);
    setDraft(getDefaultDraft(projectId));
  }, [projectId]);

  // Title and description
  const setTitle = useCallback((title: string) => updateDraft('title', title), [updateDraft]);
  const setDescription = useCallback((description: string) => updateDraft('description', description), [updateDraft]);

  // Classification
  const setCategory = useCallback((category: TaskCategory | '') => updateDraft('category', category), [updateDraft]);
  const setPriority = useCallback((priority: TaskPriority | '') => updateDraft('priority', priority), [updateDraft]);
  const setComplexity = useCallback((complexity: TaskComplexity | '') => updateDraft('complexity', complexity), [updateDraft]);
  const setImpact = useCallback((impact: TaskImpact | '') => updateDraft('impact', impact), [updateDraft]);

  // Agent configuration
  const setProfileId = useCallback((profileId: string | undefined) => updateDraft('profileId', profileId), [updateDraft]);
  const setModel = useCallback((model: ModelType | '') => updateDraft('model', model), [updateDraft]);
  const setThinkingLevel = useCallback((thinkingLevel: ThinkingLevel | '') => updateDraft('thinkingLevel', thinkingLevel), [updateDraft]);
  const setPhaseModels = useCallback((phaseModels: PhaseModelConfig | undefined) => updateDraft('phaseModels', phaseModels), [updateDraft]);
  const setPhaseThinking = useCallback((phaseThinking: PhaseThinkingConfig | undefined) => updateDraft('phaseThinking', phaseThinking), [updateDraft]);

  // Images and referenced files
  const setImages = useCallback((images: ImageAttachment[]) => updateDraft('images', images), [updateDraft]);
  const setReferencedFiles = useCallback((files: ReferencedFile[]) => updateDraft('referencedFiles', files), [updateDraft]);

  // Review settings
  const setRequireReviewBeforeCoding = useCallback((require: boolean) => updateDraft('requireReviewBeforeCoding', require), [updateDraft]);

  // Focus Mode - enables sequential single-task execution with regression testing
  const setFocusMode = useCallback((enabled: boolean) => {
    setDraft((prev) => {
      const newDraft: TaskDraft = {
        ...prev,
        focusMode: enabled,
        savedAt: new Date(),
      };
      // Mutual exclusion: if Focus Mode is enabled and YOLO mode is not 'standard',
      // reset YOLO mode to 'standard'
      if (enabled && prev.yoloMode !== 'standard') {
        newDraft.yoloMode = 'standard';
      }
      return newDraft;
    });
  }, []);

  // YOLO Mode - rapid prototyping with modified testing behavior
  const setYoloMode = useCallback((mode: YoloMode) => {
    setDraft((prev) => {
      const newDraft: TaskDraft = {
        ...prev,
        yoloMode: mode,
        savedAt: new Date(),
      };
      // Mutual exclusion: if a non-standard YOLO mode is selected,
      // disable Focus Mode
      if (mode !== 'standard' && prev.focusMode) {
        newDraft.focusMode = false;
      }
      return newDraft;
    });
  }, []);

  // Computed flags for mutual exclusion UI
  const isFocusModeDisabled = draft.yoloMode !== 'standard';
  const isYoloModeDisabled = draft.focusMode === true;

  return {
    draft,
    setDraft,
    updateDraft,
    resetDraft,
    // Individual setters
    setTitle,
    setDescription,
    setCategory,
    setPriority,
    setComplexity,
    setImpact,
    setProfileId,
    setModel,
    setThinkingLevel,
    setPhaseModels,
    setPhaseThinking,
    setImages,
    setReferencedFiles,
    setRequireReviewBeforeCoding,
    // Focus Mode and YOLO Mode
    setFocusMode,
    setYoloMode,
    // Mutual exclusion flags
    isFocusModeDisabled,
    isYoloModeDisabled,
    // Focus Mode state for convenience
    focusMode: draft.focusMode ?? false,
    yoloMode: draft.yoloMode ?? 'standard',
  };
}

/**
 * TaskCreationWizard component
 *
 * Multi-step wizard for creating new tasks with:
 * - Step 1: Basic info (title, description, images)
 * - Step 2: Classification (category, priority, complexity, impact)
 * - Step 3: Configuration (model, thinking, review settings, Focus/YOLO modes)
 * - Step 4: Review and submit
 */
export function TaskCreationWizard({
  projectId,
  isOpen,
  onClose,
  onSubmit,
  disabled = false,
}: TaskCreationWizardProps) {
  const [currentStep, setCurrentStep] = useState(0);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const {
    draft,
    resetDraft,
    setTitle,
    setDescription,
    setCategory,
    setPriority,
    setComplexity,
    setImpact,
    setProfileId,
    setModel,
    setThinkingLevel,
    setPhaseModels,
    setPhaseThinking,
    setImages,
    setReferencedFiles,
    setRequireReviewBeforeCoding,
    setFocusMode,
    setYoloMode,
    isFocusModeDisabled,
    isYoloModeDisabled,
    focusMode,
    yoloMode,
  } = useTaskCreationWizard(projectId);

  // Handle form submission
  const handleSubmit = useCallback(async () => {
    if (isSubmitting || disabled) return;

    try {
      setIsSubmitting(true);
      await onSubmit(draft);
      resetDraft();
      onClose();
    } catch (error) {
      // Error handling should be done by the parent component
      throw error;
    } finally {
      setIsSubmitting(false);
    }
  }, [draft, disabled, isSubmitting, onClose, onSubmit, resetDraft]);

  // Handle dialog close - draft is auto-saved
  const handleClose = useCallback(() => {
    // Draft is already auto-saved via useEffect
    onClose();
  }, [onClose]);

  // Handle step navigation
  const goToNextStep = useCallback(() => {
    setCurrentStep((prev) => Math.min(prev + 1, 3));
  }, []);

  const goToPreviousStep = useCallback(() => {
    setCurrentStep((prev) => Math.max(prev - 1, 0));
  }, []);

  // Reset step when dialog opens
  useEffect(() => {
    if (isOpen) {
      setCurrentStep(0);
    }
  }, [isOpen]);

  if (!isOpen) {
    return null;
  }

  // Note: The actual UI rendering would use Radix UI components
  // This is a skeleton that exposes the state management API
  // The actual UI implementation is in task-form/TaskFormFields.tsx

  return (
    <div
      data-testid="task-creation-wizard"
      data-focus-mode={focusMode}
      data-yolo-mode={yoloMode}
      data-focus-mode-disabled={isFocusModeDisabled}
      data-yolo-mode-disabled={isYoloModeDisabled}
    >
      {/* Wizard content rendered by child components */}
      {/* State and callbacks are passed to TaskFormFields */}
    </div>
  );
}

export default TaskCreationWizard;
