/**
 * TaskFormFields - Form fields for task creation wizard
 *
 * Contains the Focus Mode and YOLO Mode UI components for the task creation dialog.
 * Focus Mode enables sequential single-task execution with regression testing.
 * YOLO Mode enables rapid prototyping with modified testing behavior.
 *
 * These modes are mutually exclusive:
 * - Focus Mode can only be enabled when YOLO Mode is 'standard'
 * - Non-standard YOLO modes disable Focus Mode
 */

import * as React from 'react';
import * as Checkbox from '@radix-ui/react-checkbox';
import * as Select from '@radix-ui/react-select';
import { Check, ChevronDown } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { YoloMode } from '@shared/types/task';

/**
 * Props for the execution modes section (Focus Mode + YOLO Mode)
 */
export interface ExecutionModeFieldsProps {
  /** Unique prefix for form field IDs */
  prefix?: string;
  /** Whether the form is disabled */
  disabled?: boolean;
  /** Focus Mode enabled state */
  focusMode: boolean;
  /** YOLO Mode value */
  yoloMode: YoloMode;
  /** Whether Focus Mode checkbox is disabled (when non-standard YOLO mode selected) */
  isFocusModeDisabled: boolean;
  /** Whether YOLO Mode dropdown is disabled (when Focus Mode is enabled) */
  isYoloModeDisabled: boolean;
  /** Callback when Focus Mode changes */
  onFocusModeChange: (enabled: boolean) => void;
  /** Callback when YOLO Mode changes */
  onYoloModeChange: (mode: YoloMode) => void;
}

/**
 * YOLO Mode options for the dropdown
 */
const YOLO_MODE_OPTIONS: { value: YoloMode; labelKey: string; descriptionKey: string }[] = [
  {
    value: 'standard',
    labelKey: 'tasks:form.yoloModeStandardLabel',
    descriptionKey: 'tasks:form.yoloModeStandardDescription',
  },
  {
    value: 'yolo',
    labelKey: 'tasks:form.yoloModeYoloLabel',
    descriptionKey: 'tasks:form.yoloModeYoloDescription',
  },
  {
    value: 'yolo_review',
    labelKey: 'tasks:form.yoloModeYoloReviewLabel',
    descriptionKey: 'tasks:form.yoloModeYoloReviewDescription',
  },
  {
    value: 'yolo_staged',
    labelKey: 'tasks:form.yoloModeYoloStagedLabel',
    descriptionKey: 'tasks:form.yoloModeYoloStagedDescription',
  },
];

/**
 * ExecutionModeFields - Focus Mode and YOLO Mode UI components
 *
 * Renders:
 * - Focus Mode checkbox with description
 * - YOLO Mode checkbox with dropdown for mode selection
 *
 * Implements mutual exclusion:
 * - Focus Mode is disabled when a non-standard YOLO mode is selected
 * - YOLO dropdown options (except Standard) are grayed when Focus Mode is enabled
 */
export function ExecutionModeFields({
  prefix = '',
  disabled = false,
  focusMode,
  yoloMode,
  isFocusModeDisabled,
  isYoloModeDisabled,
  onFocusModeChange,
  onYoloModeChange,
}: ExecutionModeFieldsProps) {
  const { t } = useTranslation();

  // Handle YOLO mode checkbox toggle
  const handleYoloCheckboxChange = React.useCallback(
    (checked: boolean) => {
      if (checked) {
        // When enabling YOLO, default to 'yolo' mode
        onYoloModeChange('yolo');
      } else {
        // When disabling, reset to 'standard'
        onYoloModeChange('standard');
      }
    },
    [onYoloModeChange]
  );

  // Is YOLO mode currently active (not standard)?
  const isYoloActive = yoloMode !== 'standard';

  return (
    <div className="space-y-4">
      {/* Focus Mode Toggle */}
      <div className="flex items-start gap-3 p-4 rounded-lg border border-border bg-muted/30">
        <Checkbox.Root
          id={`${prefix}focus-mode`}
          checked={focusMode}
          onCheckedChange={(checked) => onFocusModeChange(checked === true)}
          disabled={disabled || isFocusModeDisabled}
          className="mt-0.5 h-4 w-4 shrink-0 rounded-sm border border-primary ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 data-[state=checked]:bg-primary data-[state=checked]:text-primary-foreground"
        >
          <Checkbox.Indicator className="flex items-center justify-center">
            <Check className="h-3 w-3" />
          </Checkbox.Indicator>
        </Checkbox.Root>
        <div className="flex-1 space-y-1">
          <label
            htmlFor={`${prefix}focus-mode`}
            className={`text-sm font-medium cursor-pointer ${
              isFocusModeDisabled ? 'text-muted-foreground' : 'text-foreground'
            }`}
          >
            {t('tasks:form.focusModeLabel', 'Focus Mode')}
          </label>
          <p className="text-xs text-muted-foreground">
            {t(
              'tasks:form.focusModeDescription',
              'Execute one subtask at a time with regression testing after each completion. Helps ensure stability before moving to the next task.'
            )}
          </p>
          {isFocusModeDisabled && (
            <p className="text-xs text-amber-500">
              {t(
                'tasks:form.focusModeDisabledHint',
                'Disable YOLO Mode to enable Focus Mode'
              )}
            </p>
          )}
        </div>
      </div>

      {/* YOLO Mode Toggle with Dropdown */}
      <div className="flex items-start gap-3 p-4 rounded-lg border border-border bg-muted/30">
        <Checkbox.Root
          id={`${prefix}yolo-mode`}
          checked={isYoloActive}
          onCheckedChange={handleYoloCheckboxChange}
          disabled={disabled || isYoloModeDisabled}
          className="mt-0.5 h-4 w-4 shrink-0 rounded-sm border border-primary ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 data-[state=checked]:bg-primary data-[state=checked]:text-primary-foreground"
        >
          <Checkbox.Indicator className="flex items-center justify-center">
            <Check className="h-3 w-3" />
          </Checkbox.Indicator>
        </Checkbox.Root>
        <div className="flex-1 space-y-2">
          <div className="flex items-center gap-2">
            <label
              htmlFor={`${prefix}yolo-mode`}
              className={`text-sm font-medium cursor-pointer ${
                isYoloModeDisabled ? 'text-muted-foreground' : 'text-foreground'
              }`}
            >
              {t('tasks:form.yoloModeLabel', 'YOLO Mode')}
            </label>
            {/* YOLO Mode Dropdown - only shown when YOLO is active */}
            {isYoloActive && (
              <Select.Root
                value={yoloMode}
                onValueChange={(value) => onYoloModeChange(value as YoloMode)}
                disabled={disabled}
              >
                <Select.Trigger
                  className="inline-flex items-center justify-between gap-1 rounded-md border border-input bg-background px-2 py-1 text-xs ring-offset-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                  aria-label={t('tasks:form.yoloModeSelectLabel', 'Select YOLO mode')}
                >
                  <Select.Value />
                  <Select.Icon>
                    <ChevronDown className="h-3 w-3 opacity-50" />
                  </Select.Icon>
                </Select.Trigger>
                <Select.Portal>
                  <Select.Content
                    className="overflow-hidden rounded-md border bg-popover text-popover-foreground shadow-md"
                    position="popper"
                    sideOffset={4}
                  >
                    <Select.Viewport className="p-1">
                      {YOLO_MODE_OPTIONS.filter((opt) => opt.value !== 'standard').map(
                        (option) => (
                          <Select.Item
                            key={option.value}
                            value={option.value}
                            className="relative flex cursor-pointer select-none items-center rounded-sm px-2 py-1.5 text-xs outline-none focus:bg-accent focus:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50"
                          >
                            <Select.ItemText>
                              {t(option.labelKey, option.value)}
                            </Select.ItemText>
                            <Select.ItemIndicator className="absolute right-2 flex items-center justify-center">
                              <Check className="h-3 w-3" />
                            </Select.ItemIndicator>
                          </Select.Item>
                        )
                      )}
                    </Select.Viewport>
                  </Select.Content>
                </Select.Portal>
              </Select.Root>
            )}
          </div>
          <p className="text-xs text-muted-foreground">
            {t(
              'tasks:form.yoloModeDescription',
              'Skip browser testing for rapid prototyping. Use with caution as this may introduce regressions.'
            )}
          </p>
          {isYoloActive && (
            <p className="text-xs text-muted-foreground italic">
              {yoloMode === 'yolo' &&
                t(
                  'tasks:form.yoloModeYoloDescription',
                  'Skips all browser testing for fastest iteration'
                )}
              {yoloMode === 'yolo_review' &&
                t(
                  'tasks:form.yoloModeYoloReviewDescription',
                  'Skips testing but adds periodic code reviews every 5 tasks'
                )}
              {yoloMode === 'yolo_staged' &&
                t(
                  'tasks:form.yoloModeYoloStagedDescription',
                  'Skips testing until 75% completion, then enables full testing'
                )}
            </p>
          )}
          {isYoloModeDisabled && (
            <p className="text-xs text-amber-500">
              {t(
                'tasks:form.yoloModeDisabledHint',
                'Disable Focus Mode to enable YOLO Mode'
              )}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * Props for the full TaskFormFields component
 */
export interface TaskFormFieldsProps {
  /** Unique prefix for form field IDs */
  prefix?: string;
  /** Whether the form is disabled */
  disabled?: boolean;
  /** Review settings */
  requireReviewBeforeCoding: boolean;
  onRequireReviewChange: (require: boolean) => void;
  /** Focus Mode settings */
  focusMode: boolean;
  onFocusModeChange: (enabled: boolean) => void;
  /** YOLO Mode settings */
  yoloMode: YoloMode;
  onYoloModeChange: (mode: YoloMode) => void;
  /** Mutual exclusion flags */
  isFocusModeDisabled: boolean;
  isYoloModeDisabled: boolean;
}

/**
 * TaskFormFields - Complete form fields for task creation
 *
 * Includes:
 * - Review Requirement Toggle
 * - Focus Mode Toggle
 * - YOLO Mode Toggle with Dropdown
 */
export function TaskFormFields({
  prefix = '',
  disabled = false,
  requireReviewBeforeCoding,
  onRequireReviewChange,
  focusMode,
  onFocusModeChange,
  yoloMode,
  onYoloModeChange,
  isFocusModeDisabled,
  isYoloModeDisabled,
}: TaskFormFieldsProps) {
  const { t } = useTranslation();

  return (
    <div className="space-y-4">
      {/* Review Requirement Toggle */}
      <div className="flex items-start gap-3 p-4 rounded-lg border border-border bg-muted/30">
        <Checkbox.Root
          id={`${prefix}require-review`}
          checked={requireReviewBeforeCoding}
          onCheckedChange={(checked) => onRequireReviewChange(checked === true)}
          disabled={disabled}
          className="mt-0.5 h-4 w-4 shrink-0 rounded-sm border border-primary ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 data-[state=checked]:bg-primary data-[state=checked]:text-primary-foreground"
        >
          <Checkbox.Indicator className="flex items-center justify-center">
            <Check className="h-3 w-3" />
          </Checkbox.Indicator>
        </Checkbox.Root>
        <div className="flex-1 space-y-1">
          <label
            htmlFor={`${prefix}require-review`}
            className="text-sm font-medium text-foreground cursor-pointer"
          >
            {t('tasks:form.requireReviewLabel', 'Require human review')}
          </label>
          <p className="text-xs text-muted-foreground">
            {t(
              'tasks:form.requireReviewDescription',
              'Pause for human review of spec and implementation plan before coding starts.'
            )}
          </p>
        </div>
      </div>

      {/* Execution Mode Fields (Focus Mode + YOLO Mode) */}
      <ExecutionModeFields
        prefix={prefix}
        disabled={disabled}
        focusMode={focusMode}
        yoloMode={yoloMode}
        isFocusModeDisabled={isFocusModeDisabled}
        isYoloModeDisabled={isYoloModeDisabled}
        onFocusModeChange={onFocusModeChange}
        onYoloModeChange={onYoloModeChange}
      />
    </div>
  );
}

export default TaskFormFields;
