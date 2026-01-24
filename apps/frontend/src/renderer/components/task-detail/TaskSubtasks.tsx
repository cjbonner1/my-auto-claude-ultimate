import { useState, useEffect } from 'react';
import { CheckCircle2, Clock, XCircle, AlertCircle, ListChecks, FileCode, ChevronDown, ChevronRight, FileText } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { ScrollArea } from '../ui/scroll-area';
import { Tooltip, TooltipContent, TooltipTrigger } from '../ui/tooltip';
import { cn, calculateProgress } from '../../lib/utils';
import type { Task, TaskLogs, TaskLogEntry } from '../../../shared/types';

interface TaskSubtasksProps {
  task: Task;
  phaseLogs: TaskLogs | null;
}

function getSubtaskStatusIcon(status: string) {
  switch (status) {
    case 'completed':
      return <CheckCircle2 className="h-4 w-4 text-[var(--success)]" />;
    case 'in_progress':
      return <Clock className="h-4 w-4 text-[var(--info)] animate-pulse" />;
    case 'failed':
      return <XCircle className="h-4 w-4 text-[var(--error)]" />;
    default:
      return <AlertCircle className="h-4 w-4 text-muted-foreground" />;
  }
}

export function TaskSubtasks({ task, phaseLogs }: TaskSubtasksProps) {
  const { t } = useTranslation(['tasks']);
  const progress = calculateProgress(task.subtasks);
  const [expandedLogs, setExpandedLogs] = useState<Set<string>>(new Set());

  // Auto-expand logs for the currently active subtask
  useEffect(() => {
    const activeSubtask = task.subtasks.find(subtask => subtask.status === 'in_progress');
    if (activeSubtask && !expandedLogs.has(activeSubtask.id)) {
      setExpandedLogs(prev => new Set(prev).add(activeSubtask.id));
    }
  }, [task.subtasks, expandedLogs]);

  const toggleLogs = (subtaskId: string) => {
    setExpandedLogs(prev => {
      const newSet = new Set(prev);
      if (newSet.has(subtaskId)) {
        newSet.delete(subtaskId);
      } else {
        newSet.add(subtaskId);
      }
      return newSet;
    });
  };

  // Get logs for a specific subtask (last 10 entries)
  const getSubtaskLogs = (subtaskId: string): TaskLogEntry[] => {
    if (!phaseLogs) return [];

    // Collect all entries from all phases that match this subtask_id
    const allEntries: TaskLogEntry[] = [];
    Object.values(phaseLogs.phases).forEach(phaseLog => {
      const subtaskEntries = phaseLog.entries.filter(entry => entry.subtask_id === subtaskId);
      allEntries.push(...subtaskEntries);
    });

    // Sort by timestamp (most recent last) and take last 10
    return allEntries
      .sort((a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime())
      .slice(-10);
  };

  // Format timestamp to readable format
  const formatTimestamp = (timestamp: string): string => {
    const date = new Date(timestamp);
    return date.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false
    });
  };

  return (
    <ScrollArea className="h-full">
      <div className="p-4 space-y-3">
        {task.subtasks.length === 0 ? (
          <div className="text-center py-12">
            <ListChecks className="h-10 w-10 mx-auto mb-3 text-muted-foreground/30" />
            <p className="text-sm font-medium text-muted-foreground mb-1">No subtasks defined</p>
            <p className="text-xs text-muted-foreground/70">
              Implementation subtasks will appear here after planning
            </p>
          </div>
        ) : (
          <>
            {/* Progress summary */}
            <div className="flex items-center justify-between text-xs text-muted-foreground pb-2 border-b border-border/50">
              <span>{task.subtasks.filter(c => c.status === 'completed').length} of {task.subtasks.length} completed</span>
              <span className="tabular-nums">{progress}%</span>
            </div>
            {task.subtasks.map((subtask, index) => (
              <div
                key={subtask.id}
                className={cn(
                  'rounded-xl border border-border bg-secondary/30 p-3 transition-all duration-200 hover:bg-secondary/50',
                  subtask.status === 'in_progress' && 'border-[var(--info)] border-2 bg-[var(--info-light)] ring-2 ring-info/30 shadow-lg shadow-info/20',
                  subtask.status === 'completed' && 'border-[var(--success)]/50 bg-[var(--success-light)]',
                  subtask.status === 'failed' && 'border-[var(--error)]/50 bg-[var(--error-light)]'
                )}
              >
                <div className="flex items-start gap-2">
                  {getSubtaskStatusIcon(subtask.status)}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className={cn(
                        'text-[10px] font-medium px-1.5 py-0.5 rounded-full',
                        subtask.status === 'completed' ? 'bg-success/20 text-success' :
                        subtask.status === 'in_progress' ? 'bg-info/20 text-info' :
                        subtask.status === 'failed' ? 'bg-destructive/20 text-destructive' :
                        'bg-muted text-muted-foreground'
                      )}>
                        #{index + 1}
                      </span>
                      {subtask.status === 'in_progress' && (
                        <Badge
                          variant="default"
                          className="text-[10px] px-1.5 py-0 h-5 bg-[var(--info)] text-white font-semibold animate-pulse"
                        >
                          ACTIVE
                        </Badge>
                      )}
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <span className="text-sm font-medium text-foreground truncate cursor-default">
                            {subtask.title || t('tasks:subtasks.untitled')}
                          </span>
                        </TooltipTrigger>
                        <TooltipContent side="top" className="max-w-xs">
                          <p className="text-xs">{subtask.title || t('tasks:subtasks.untitled')}</p>
                        </TooltipContent>
                      </Tooltip>
                    </div>
                    <Tooltip>
                      <TooltipTrigger asChild>
                        <p className="mt-1 text-xs text-muted-foreground line-clamp-2 cursor-default">
                          {subtask.description}
                        </p>
                      </TooltipTrigger>
                      {subtask.description && subtask.description.length > 80 && (
                        <TooltipContent side="bottom" className="max-w-sm">
                          <p className="text-xs">{subtask.description}</p>
                        </TooltipContent>
                      )}
                    </Tooltip>
                    {subtask.files && subtask.files.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {subtask.files.map((file) => (
                          <Tooltip key={file}>
                            <TooltipTrigger asChild>
                              <Badge
                                variant="secondary"
                                className="text-xs font-mono cursor-help"
                              >
                                <FileCode className="mr-1 h-3 w-3" />
                                {file.split('/').pop()}
                              </Badge>
                            </TooltipTrigger>
                            <TooltipContent side="top" className="font-mono text-xs">
                              {file}
                            </TooltipContent>
                          </Tooltip>
                        ))}
                      </div>
                    )}
                    {/* Show/Hide Logs toggle button */}
                    <div className="mt-2">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => toggleLogs(subtask.id)}
                        className="h-7 px-2 text-xs hover:bg-secondary"
                      >
                        {expandedLogs.has(subtask.id) ? (
                          <ChevronDown className="h-3 w-3 mr-1" />
                        ) : (
                          <ChevronRight className="h-3 w-3 mr-1" />
                        )}
                        <FileText className="h-3 w-3 mr-1" />
                        {expandedLogs.has(subtask.id) ? 'Hide Logs' : 'Show Logs'}
                      </Button>
                    </div>
                    {/* Expandable logs section */}
                    {expandedLogs.has(subtask.id) && (
                      <div className="mt-2 p-2 rounded-lg bg-muted/50 border border-border/50">
                        <div className="text-xs text-muted-foreground font-mono space-y-1">
                          <p className="mb-1 font-semibold text-foreground/80">Subtask Logs (Last 10 Entries):</p>
                          {(() => {
                            const logs = getSubtaskLogs(subtask.id);
                            if (logs.length === 0) {
                              return (
                                <p className="text-muted-foreground/70 italic">
                                  No logs available for this subtask yet.
                                </p>
                              );
                            }
                            return logs.map((entry, idx) => (
                              <div key={idx} className="flex gap-2 py-0.5">
                                <span className="text-muted-foreground/60 shrink-0">
                                  {formatTimestamp(entry.timestamp)}
                                </span>
                                <span className="text-foreground/80 break-all">
                                  {entry.content}
                                </span>
                              </div>
                            ));
                          })()}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </>
        )}
      </div>
    </ScrollArea>
  );
}
