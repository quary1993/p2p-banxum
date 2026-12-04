import { useMemo, useState, type FormEvent, type ReactNode } from "react";
import type {
  AdminTask,
  AdminTaskCreateRequest,
  AdminTaskEvent,
  AdminLookupResult,
  AdminTaskPriorityEnum,
  AdminTaskStatusEnum,
  AdminTaskTypeEnum,
  PatchedAdminTaskUpdateRequest,
  V1AdminOpsTasksListParams
} from "../api/generated/banxumApi";
import {
  AdminTaskPriorityEnum as TaskPriority,
  AdminTaskStatusEnum as TaskStatus,
  AdminTaskTypeEnum as TaskType,
  useV1AdminOpsTasksCreate,
  useV1AdminOpsTasksPartialUpdate
} from "../api/generated/banxumApi";
import { isFixturePreview } from "../investorPortal/data";
import {
  formatDateTime,
  zurichDateKey,
  zurichDateTimeInputToIso,
  zurichDateTimeInputValue
} from "../investorPortal/format";
import {
  Banner,
  Button,
  Card,
  Chip,
  Empty,
  Field,
  Modal,
  type Tone
} from "../investorPortal/ui";
import { adminTaskEventsFixture, adminTasksFixture } from "./adminFixtures";
import { useAdminBusinessDate } from "./adminBusinessDate";
import { TaskAccountLinks, TaskActionBlock } from "./TaskActions";
import { useAdminParam, useAdminSegments } from "./adminRoute";
import {
  useAdminBorrowerLookupData,
  useAdminDocumentTemplateVersionLookupData,
  useAdminInvestorLookupData,
  useAdminKycCaseLookupData,
  useAdminLoanLookupData,
  useAdminPrimaryOrderLookupData,
  useAdminSecondaryListingLookupData,
  taskEventAssigneeText,
  taskEventStatusText,
  objectTypeLabel,
  taskTypeLabel,
  useAdminTaskEventsData,
  useAdminTasksData,
  useAdminUserLookupData,
  useAdminWithdrawalLookupData
} from "./data";
import { useAdminSessionUser } from "./adminSessionUser";

const taskTypeOptions = Object.values(TaskType);
const taskStatusOptions = Object.values(TaskStatus);
const taskPriorityOptions = Object.values(TaskPriority);
const relatedObjectTypeOptions = [
  "",
  "User",
  "Investor",
  "BorrowerEntity",
  "Loan",
  "KycVerificationCase",
  "InvestorWithdrawalRequest",
  "PrimaryInvestmentOrder",
  "SecondaryMarketListing",
  "DocumentTemplateVersion",
  "ReconciliationSnapshot",
  "BankOperation",
  "OutboxMessage"
] as const;

type TaskFilters = {
  status: "" | AdminTaskStatusEnum;
  priority: "" | AdminTaskPriorityEnum;
  taskType: "" | AdminTaskTypeEnum;
  search: string;
};

function enumParam<T extends string>(value: string, options: readonly T[]): "" | T {
  return (options as readonly string[]).includes(value) ? (value as T) : "";
}

function labelize(value: string | null | undefined) {
  if (!value) return "-";
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function priorityTone(priority: string): Tone {
  if (priority === "urgent") return "bad";
  if (priority === "high") return "warn";
  if (priority === "low") return "neutral";
  return "info";
}

function statusTone(status: string): Tone {
  if (status === "resolved") return "ok";
  if (status === "cancelled") return "neutral";
  if (status === "waiting") return "warn";
  if (status === "in_progress") return "info";
  return "accent";
}

function errorMessage(error: unknown) {
  if (error instanceof Error) return error.message;
  return "The task request failed. Try again or check the backend session.";
}

function refetchLive(refetch: () => Promise<unknown>) {
  if (!isFixturePreview) void refetch();
}

// Due times are entered and shown as Europe/Zurich wall time, whatever the browser's time zone,
// and converted explicitly; reading the server string as browser-local time moved the due time by
// the browser's UTC offset on every save (FRONTCODE-16).
function dueLocalValue(value: string | null | undefined) {
  return zurichDateTimeInputValue(value);
}

function taskDraft(task: AdminTask): TaskDraft {
  return {
    title: task.title,
    task_type: task.task_type as AdminTaskTypeEnum,
    priority: task.priority as AdminTaskPriorityEnum,
    status: task.status as AdminTaskStatusEnum,
    due_at: dueLocalValue(task.due_at),
    notes: task.notes,
    completion_note: task.completion_note
  };
}

/** Only the fields the admin changed, so a save cannot record changes nobody made. */
function changedTaskFields(original: TaskDraft, next: TaskDraft): PatchedAdminTaskUpdateRequest {
  const payload: PatchedAdminTaskUpdateRequest = {};
  if (next.title !== original.title) payload.title = next.title;
  if (next.task_type !== original.task_type) payload.task_type = next.task_type;
  if (next.priority !== original.priority) payload.priority = next.priority;
  if (next.status !== original.status) payload.status = next.status;
  if (next.due_at !== original.due_at) {
    if (next.due_at === "") payload.clear_due_at = true;
    else payload.due_at = localValueToIso(next.due_at);
  }
  if (next.notes !== original.notes) payload.notes = next.notes;
  if (next.completion_note !== original.completion_note) payload.completion_note = next.completion_note;
  return payload;
}

function localValueToIso(value: string) {
  return value ? zurichDateTimeInputToIso(value) || null : null;
}

function lookupDisplay(option: AdminLookupResult) {
  return `${option.label}${option.meta ? ` - ${option.meta}` : ""} (${option.id})`;
}

function RelatedObjectLookupInput({
  relatedObjectType,
  relatedObjectId,
  onRelatedObjectId,
  query,
  onQuery
}: {
  relatedObjectType: string;
  relatedObjectId: string;
  onRelatedObjectId: (value: string) => void;
  query: string;
  onQuery: (value: string) => void;
}) {
  const userLookup = useAdminUserLookupData({ q: query, limit: 20 }, relatedObjectType === "User");
  const investorLookup = useAdminInvestorLookupData({ q: query, limit: 20 }, relatedObjectType === "Investor");
  const borrowerLookup = useAdminBorrowerLookupData({ q: query, limit: 20 }, relatedObjectType === "BorrowerEntity");
  const loanLookup = useAdminLoanLookupData({ q: query, limit: 20 }, relatedObjectType === "Loan");
  const kycLookup = useAdminKycCaseLookupData({ q: query, limit: 20 }, relatedObjectType === "KycVerificationCase");
  const withdrawalLookup = useAdminWithdrawalLookupData({ q: query, limit: 20 }, relatedObjectType === "InvestorWithdrawalRequest");
  const orderLookup = useAdminPrimaryOrderLookupData({ q: query, limit: 20 }, relatedObjectType === "PrimaryInvestmentOrder");
  const listingLookup = useAdminSecondaryListingLookupData({ q: query, limit: 20 }, relatedObjectType === "SecondaryMarketListing");
  const documentLookup = useAdminDocumentTemplateVersionLookupData({ q: query, limit: 20 }, relatedObjectType === "DocumentTemplateVersion");
  const byType: Record<string, { data?: AdminLookupResult[]; isFetching?: boolean; error?: unknown }> = {
    User: userLookup,
    Investor: investorLookup,
    BorrowerEntity: borrowerLookup,
    Loan: loanLookup,
    KycVerificationCase: kycLookup,
    InvestorWithdrawalRequest: withdrawalLookup,
    PrimaryInvestmentOrder: orderLookup,
    SecondaryMarketListing: listingLookup,
    DocumentTemplateVersion: documentLookup
  };
  const lookup = byType[relatedObjectType];
  const options = lookup?.data ?? [];
  const listId = `related-object-${relatedObjectType || "manual"}`;
  const value = query || relatedObjectId;

  function handleChange(rawValue: string) {
    const matched = options.find((option) => option.id === rawValue || lookupDisplay(option) === rawValue);
    if (matched) {
      onRelatedObjectId(matched.id);
      onQuery(lookupDisplay(matched));
      return;
    }
    onQuery(rawValue);
    onRelatedObjectId(rawValue);
  }

  return (
    <Field
      hint={
        lookup
          ? `${relatedObjectId ? `Selected ID: ${relatedObjectId}. ` : ""}Type at least 3 characters to search.`
          : "Manual ID entry for object types without a lookup."
      }
      label="Related object"
    >
      <input
        list={listId}
        maxLength={128}
        onChange={(event) => handleChange(event.target.value)}
        placeholder={lookup ? "Search by name, email, title, reference, or UUID" : "Internal identifier"}
        value={value}
      />
      <datalist id={listId}>
        {options.map((option) => (
          <option key={option.id} value={lookupDisplay(option)} />
        ))}
      </datalist>
      {lookup?.error ? <span className="field-error">{errorMessage(lookup.error)}</span> : null}
      {lookup?.isFetching ? <span className="field-help">Searching...</span> : null}
    </Field>
  );
}

function isTerminalStatus(status: string) {
  return status === "resolved" || status === "cancelled";
}

function taskMatchesSearch(task: AdminTask, search: string) {
  const normalized = search.trim().toLowerCase();
  if (!normalized) return true;
  return [
    task.title,
    task.notes,
    task.related_object_type,
    task.related_object_id,
    task.task_type,
    task.status,
    task.priority,
    task.assigned_admin_name ?? ""
  ].some((value) => value.toLowerCase().includes(normalized));
}

function eventForPreview(
  task: AdminTask,
  eventType: string,
  previousStatus: string,
  newStatus: string,
  note: string,
  metadata: Record<string, unknown> = {}
): AdminTaskEvent {
  return {
    id: `preview-event-${task.id}-${Date.now()}`,
    task_id: task.id,
    event_type: eventType,
    actor_user_id: "preview-admin",
    actor_account_type: "admin",
    actor_name: "Preview admin",
    previous_status: previousStatus,
    new_status: newStatus,
    note,
    metadata: { preview: true, ...metadata },
    occurred_at: new Date().toISOString()
  };
}

export function AdminTasksPanel() {
  const today = useAdminBusinessDate();
  const sessionUser = useAdminSessionUser();
  // Filters and the open task live in the URL (/admin/tasks/<taskId>?status=...).
  const [statusParam, setStatusParam] = useAdminParam("status");
  const [priorityParam, setPriorityParam] = useAdminParam("priority");
  const [typeParam, setTypeParam] = useAdminParam("type");
  const [searchParam, setSearchParam] = useAdminParam("q");
  const filters: TaskFilters = {
    status: enumParam(statusParam, taskStatusOptions),
    priority: enumParam(priorityParam, taskPriorityOptions),
    taskType: enumParam(typeParam, taskTypeOptions),
    search: searchParam
  };
  const [segments, setSegments] = useAdminSegments("tasks");
  const selectedTaskId = segments[0] ?? null;
  const setSelectedTaskId = (taskId: string | null) => setSegments(taskId ? [taskId] : []);
  const [previewTasks, setPreviewTasks] = useState(adminTasksFixture);
  const [previewEvents, setPreviewEvents] = useState(adminTaskEventsFixture);
  const [creating, setCreating] = useState(false);

  const params: V1AdminOpsTasksListParams = useMemo(() => {
    const next: V1AdminOpsTasksListParams = { limit: 100 };
    if (filters.status) next.status = filters.status;
    if (filters.priority) next.priority = filters.priority;
    if (filters.taskType) next.task_type = filters.taskType;
    return next;
  }, [filters.priority, filters.status, filters.taskType]);

  const tasksQuery = useAdminTasksData(params);
  const liveTasks = tasksQuery.data ?? [];
  const baseTasks = isFixturePreview ? previewTasks : liveTasks;
  const tasks = baseTasks.filter((task) => taskMatchesSearch(task, filters.search));
  const selectedTask = baseTasks.find((task) => task.id === selectedTaskId) ?? null;
  const eventsQuery = useAdminTaskEventsData(selectedTaskId);
  const selectedEvents = isFixturePreview
    ? selectedTaskId
      ? (previewEvents[selectedTaskId] ?? [])
      : []
    : (eventsQuery.data ?? []);
  const openCount = baseTasks.filter((task) => !task.is_terminal).length;
  const urgentCount = baseTasks.filter((task) => task.priority === "urgent" && !task.is_terminal).length;
  const dueTodayCount = baseTasks.filter((task) => zurichDateKey(task.due_at) === today && !task.is_terminal).length;

  function updatePreviewTask(taskId: string, changes: PatchedAdminTaskUpdateRequest) {
    setPreviewTasks((current) =>
      current.map((task) => {
        if (task.id !== taskId) return task;
        const previousStatus = task.status;
        const nextStatus = changes.status ?? task.status;
        const nextTask: AdminTask = {
          ...task,
          task_type: changes.task_type ?? task.task_type,
          title: changes.title ?? task.title,
          priority: changes.priority ?? task.priority,
          status: nextStatus,
          assigned_admin_id: changes.clear_assigned_admin ? null : changes.assigned_admin_id ?? task.assigned_admin_id,
          assigned_admin_name: changes.clear_assigned_admin ? "" : changes.assigned_admin_id ? (sessionUser?.name ?? "Preview admin") : task.assigned_admin_name,
          due_at: changes.clear_due_at ? null : changes.due_at ?? task.due_at,
          notes: changes.notes ?? task.notes,
          completion_note: changes.completion_note ?? task.completion_note,
          completed_at: isTerminalStatus(nextStatus) ? (task.completed_at ?? new Date().toISOString()) : null,
          is_terminal: isTerminalStatus(nextStatus),
          updated_at: new Date().toISOString()
        };
        setPreviewEvents((events) => ({
          ...events,
          [taskId]: [
            ...(events[taskId] ?? []),
            eventForPreview(
              nextTask,
              previousStatus !== nextStatus ? "status_changed" : nextTask.assigned_admin_id !== task.assigned_admin_id ? "assigned" : "updated",
              previousStatus,
              nextStatus,
              changes.completion_note || changes.notes || "Task updated in preview mode.",
              nextTask.assigned_admin_id !== task.assigned_admin_id
                ? {
                    changes: {
                      assigned_admin_id: {
                        previous: task.assigned_admin_id ?? "",
                        new: nextTask.assigned_admin_id ?? "",
                        previous_name: task.assigned_admin_name,
                        new_name: nextTask.assigned_admin_name
                      }
                    }
                  }
                : undefined
            )
          ]
        }));
        return nextTask;
      })
    );
  }

  function createPreviewTask(data: AdminTaskCreateRequest) {
    const task: AdminTask = {
      id: `preview-task-${Date.now()}`,
      task_type: data.task_type,
      title: data.title,
      priority: data.priority ?? "normal",
      status: "open",
      assigned_admin_id: data.assigned_admin_id ?? null,
      assigned_admin_name: "",
      created_by_id: "preview-admin",
      due_at: data.due_at ?? null,
      notes: data.notes ?? "",
      related_object_type: data.related_object_type ?? "",
      related_object_id: data.related_object_id ?? "",
      subject_user_id: null,
      completed_at: null,
      completion_note: "",
      is_terminal: false,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString()
    };
    setPreviewTasks((current) => [task, ...current]);
    setPreviewEvents((events) => ({
      ...events,
      [task.id]: [eventForPreview(task, "created", "", "open", "Task created in preview mode.")]
    }));
    setSelectedTaskId(task.id);
  }

  return (
    <div className="admin-content">
      {isFixturePreview ? (
        <Banner tone="info" title="Preview task data">
          This task queue uses dummy operational records. Create and update actions are local only in preview mode.
        </Banner>
      ) : null}

      <section className="admin-kpi-grid" aria-label="Task summary">
        <StatLike label="Open tasks" value={openCount} sub={`${baseTasks.length} total returned`} />
        <StatLike label="Urgent tasks" value={urgentCount} sub="Non-terminal urgent priority" />
        <StatLike label="Due today" value={dueTodayCount} sub="Europe/Zurich operating day" />
        <StatLike label="Visible after filters" value={tasks.length} sub="Current task table" />
      </section>

      <Card padded className="admin-task-toolbar">
        <div>
          <h2>Operational task queue</h2>
          <p>Filter, create and update simple admin tasks. Detailed module actions remain in their owning screens.</p>
        </div>
        <div className="row gap-8 wrap">
          <Button icon="refresh" onClick={() => refetchLive(tasksQuery.refetch)} size="sm">
            Refresh
          </Button>
          <Button icon="plus" onClick={() => setCreating(true)} size="sm" variant="primary">
            New task
          </Button>
        </div>
      </Card>

      <Card padded>
        <div className="admin-task-filters">
          <Field label="Status">
            <select
              aria-label="Status"
              onChange={(event) => setStatusParam(event.target.value)}
              value={filters.status}
            >
              <option value="">All statuses</option>
              {taskStatusOptions.map((status) => (
                <option key={status} value={status}>{labelize(status)}</option>
              ))}
            </select>
          </Field>
          <Field label="Priority">
            <select
              aria-label="Priority"
              onChange={(event) => setPriorityParam(event.target.value)}
              value={filters.priority}
            >
              <option value="">All priorities</option>
              {taskPriorityOptions.map((priority) => (
                <option key={priority} value={priority}>{labelize(priority)}</option>
              ))}
            </select>
          </Field>
          <Field label="Type">
            <select
              aria-label="Type"
              onChange={(event) => setTypeParam(event.target.value)}
              value={filters.taskType}
            >
              <option value="">All types</option>
              {taskTypeOptions.map((taskType) => (
                <option key={taskType} value={taskType}>{taskTypeLabel(taskType)}</option>
              ))}
            </select>
          </Field>
          <Field label="Search">
            <input
              aria-label="Search"
              onChange={(event) => setSearchParam(event.target.value)}
              placeholder="Title, notes, object id"
              value={filters.search}
            />
          </Field>
        </div>
      </Card>

      {tasksQuery.error && !isFixturePreview ? (
        <Banner
          actions={<Button icon="refresh" onClick={() => refetchLive(tasksQuery.refetch)} size="sm">Retry</Button>}
          tone="bad"
          title="Could not load tasks"
        >
          {errorMessage(tasksQuery.error)}
        </Banner>
      ) : null}

      <Card className="admin-queue-panel">
        {tasks.length ? (
          <div className="table-wrap admin-table-wrap">
            <table className="admin-table admin-task-table">
              <thead>
                <tr>
                  <th>Task</th>
                  <th>Status</th>
                  <th>Priority</th>
                  <th>Assignee</th>
                  <th>Due</th>
                  <th>Related object</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((task) => (
                  <tr key={task.id} onClick={() => setSelectedTaskId(task.id)}>
                    <td>
                      <button className="admin-row-button" type="button">
                        <strong>{task.title}</strong>
                        <span>{taskTypeLabel(task.task_type)}</span>
                      </button>
                    </td>
                    <td><Chip status={task.status} tone={statusTone(task.status)}>{labelize(task.status)}</Chip></td>
                    <td><Chip dot={false} tone={priorityTone(task.priority)}>{labelize(task.priority)}</Chip></td>
                    <td>{task.assigned_admin_id ? (task.assigned_admin_name || "Assigned") : <span className="muted">No one</span>}</td>
                    <td className="mono">{formatDateTime(task.due_at)}</td>
                    <td>
                      {task.related_object_type ? (
                        <>
                          <span className="admin-object">{objectTypeLabel(task.related_object_type)}</span>
                          <span className="mono muted">{task.related_object_id}</span>
                        </>
                      ) : (
                        <span className="muted">-</span>
                      )}
                    </td>
                    <td className="mono">{formatDateTime(task.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty icon="checkCircle" title="No tasks match these filters">
            Adjust the filters or create a new internal task.
          </Empty>
        )}
      </Card>

      {creating ? (
        <CreateTaskModal
          onClose={() => setCreating(false)}
          onCreated={(task) => {
            setCreating(false);
            if (task) setSelectedTaskId(task.id);
          }}
          onPreviewCreate={createPreviewTask}
          refetchTasks={() => refetchLive(tasksQuery.refetch)}
        />
      ) : null}

      {selectedTask ? (
        <TaskDetailDrawer
          key={selectedTask.id}
          events={selectedEvents}
          eventsLoading={eventsQuery.isLoading}
          onClose={() => setSelectedTaskId(null)}
          onPreviewUpdate={updatePreviewTask}
          refetchEvents={() => refetchLive(eventsQuery.refetch)}
          refetchTasks={() => refetchLive(tasksQuery.refetch)}
          task={selectedTask}
        />
      ) : null}
    </div>
  );
}

function StatLike({ label, value, sub }: { label: string; value: number; sub: string }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      <div className="stat-sub">{sub}</div>
    </div>
  );
}

function CreateTaskModal({
  onClose,
  onCreated,
  onPreviewCreate,
  refetchTasks
}: {
  onClose: () => void;
  onCreated: (task: AdminTask | null) => void;
  onPreviewCreate: (data: AdminTaskCreateRequest) => void;
  refetchTasks: () => void;
}) {
  const createTask = useV1AdminOpsTasksCreate();
  const [taskType, setTaskType] = useState<AdminTaskTypeEnum>("other");
  const [priority, setPriority] = useState<AdminTaskPriorityEnum>("normal");
  const [title, setTitle] = useState("");
  const [dueAt, setDueAt] = useState("");
  const [notes, setNotes] = useState("");
  const [relatedObjectType, setRelatedObjectType] = useState("");
  const [relatedObjectId, setRelatedObjectId] = useState("");
  const [relatedObjectQuery, setRelatedObjectQuery] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    const payload: AdminTaskCreateRequest = {
      task_type: taskType,
      title,
      priority,
      due_at: localValueToIso(dueAt),
      notes,
      related_object_type: relatedObjectType,
      related_object_id: relatedObjectId
    };

    if (isFixturePreview) {
      onPreviewCreate(payload);
      onClose();
      return;
    }

    createTask.mutate(
      { data: payload },
      {
        onSuccess: (task) => {
          refetchTasks();
          onCreated(task);
          onClose();
        }
      }
    );
  }

  return (
    <Modal title="New admin task" onClose={onClose} wide>
      <form className="admin-task-form" onSubmit={submit}>
        <Field label="Title">
          <input
            maxLength={255}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Describe the operational action"
            required
            value={title}
          />
        </Field>
        <div className="grid grid-3">
          <Field label="Type">
            <select onChange={(event) => setTaskType(event.target.value as AdminTaskTypeEnum)} value={taskType}>
              {taskTypeOptions.map((option) => (
                <option key={option} value={option}>{taskTypeLabel(option)}</option>
              ))}
            </select>
          </Field>
          <Field label="Priority">
            <select onChange={(event) => setPriority(event.target.value as AdminTaskPriorityEnum)} value={priority}>
              {taskPriorityOptions.map((option) => (
                <option key={option} value={option}>{labelize(option)}</option>
              ))}
            </select>
          </Field>
          <Field label="Due at">
            <input onChange={(event) => setDueAt(event.target.value)} type="datetime-local" value={dueAt} />
          </Field>
        </div>
        <div className="grid grid-2">
          <Field label="Related object type">
            <select
              onChange={(event) => {
                setRelatedObjectType(event.target.value);
                setRelatedObjectId("");
                setRelatedObjectQuery("");
              }}
              value={relatedObjectType}
            >
              {relatedObjectTypeOptions.map((option) => (
                <option key={option || "none"} value={option}>
                  {option || "None / manual"}
                </option>
              ))}
            </select>
          </Field>
          <RelatedObjectLookupInput
            onQuery={setRelatedObjectQuery}
            onRelatedObjectId={setRelatedObjectId}
            query={relatedObjectQuery}
            relatedObjectId={relatedObjectId}
            relatedObjectType={relatedObjectType}
          />
        </div>
        <Field label="Notes">
          <textarea
            onChange={(event) => setNotes(event.target.value)}
            placeholder="Operational context, evidence reference, or next action"
            rows={5}
            value={notes}
          />
        </Field>
        {createTask.error ? (
          <Banner tone="bad" title="Could not create task">
            {errorMessage(createTask.error)}
          </Banner>
        ) : null}
        <div className="modal-foot inline-foot">
          <Button onClick={onClose} variant="ghost">Cancel</Button>
          <Button disabled={createTask.isPending} type="submit" variant="primary">Create task</Button>
        </div>
      </form>
    </Modal>
  );
}

type TaskDraft = {
  title: string;
  task_type: AdminTaskTypeEnum;
  priority: AdminTaskPriorityEnum;
  status: AdminTaskStatusEnum;
  due_at: string;
  notes: string;
  completion_note: string;
};

export function TaskDetailDrawer({
  task,
  events,
  eventsLoading,
  onClose,
  onPreviewUpdate,
  refetchEvents,
  refetchTasks
}: {
  task: AdminTask;
  events: AdminTaskEvent[];
  eventsLoading: boolean;
  onClose: () => void;
  onPreviewUpdate: (taskId: string, changes: PatchedAdminTaskUpdateRequest) => void;
  refetchEvents: () => void;
  refetchTasks: () => void;
}) {
  const updateTask = useV1AdminOpsTasksPartialUpdate();
  // QA 2026-12-04: who has the task. "Assign to me" and "Remove assignee" save at once and do
  // not touch the other fields of the form.
  const sessionUser = useAdminSessionUser();
  const assignTask = useV1AdminOpsTasksPartialUpdate();
  const assignedToMe = Boolean(sessionUser && task.assigned_admin_id === sessionUser.id);

  function changeAssignee(payload: PatchedAdminTaskUpdateRequest) {
    if (isFixturePreview) {
      onPreviewUpdate(task.id, payload);
      return;
    }
    assignTask.mutate(
      { taskId: task.id, data: payload },
      {
        onSuccess: () => {
          refetchTasks();
          refetchEvents();
        }
      }
    );
  }
  // Resolving only closes the task; it never performs the underlying action.
  const [pendingResolve, setPendingResolve] = useState<Partial<TaskDraft> | null>(null);
  const [edits, setDraft] = useState<Partial<TaskDraft>>({});
  const draft = { ...taskDraft(task), ...edits };

  function submitUpdate(event?: FormEvent, override?: Partial<TaskDraft>, resolveConfirmed = false) {
    event?.preventDefault();
    const next = { ...draft, ...override };
    if (next.status === "resolved" && task.status !== "resolved" && !resolveConfirmed) {
      setPendingResolve(override ?? {});
      return;
    }
    const payload = changedTaskFields(taskDraft(task), next);

    if (isFixturePreview) {
      onPreviewUpdate(task.id, payload);
      setDraft({});
      return;
    }

    updateTask.mutate(
      { taskId: task.id, data: payload },
      {
        onSuccess: () => {
          // Keep changes typed after this request was sent.
          setDraft((current) => Object.fromEntries(Object.entries(current).filter(
            ([key, value]) => next[key as keyof TaskDraft] !== value
          )));
          refetchTasks();
          refetchEvents();
        },
        // A refused status (a task that closes with its record) is not left in the form.
        onError: () =>
          setDraft((current) => {
            const kept = { ...current };
            delete kept.status;
            return kept;
          })
      }
    );
  }

  function quickStatus(status: AdminTaskStatusEnum) {
    if (status !== "resolved") setDraft((current) => ({ ...current, status }));
    submitUpdate(undefined, { status });
  }

  function confirmResolve() {
    const override = { ...pendingResolve, status: "resolved" as AdminTaskStatusEnum };
    setPendingResolve(null);
    setDraft((current) => ({ ...current, ...override }));
    submitUpdate(undefined, override, true);
  }

  return (
    // A wide drawer with two columns: the work of the task (left) and the task record (right).
    <Modal drawer xwide title={task.title} onClose={onClose}>
      <div className="admin-task-view">
      {/* The action blocks have forms of their own, so they are outside the task form:
          a form inside a form is invalid HTML and the browser drops its submit. */}
      <div className="admin-drawer-body admin-task-main">
        <div className="row gap-8 wrap">
          <Chip status={task.status} tone={statusTone(task.status)}>{labelize(task.status)}</Chip>
          <Chip dot={false} tone={priorityTone(task.priority)}>{labelize(task.priority)}</Chip>
          <Chip dot={false} tone={task.is_terminal ? "neutral" : "info"}>
            {task.is_terminal ? "Terminal" : "Open"}
          </Chip>
          <Chip dot={false} tone="neutral">{taskTypeLabel(task.task_type)}</Chip>
        </div>

        {task.notes.trim() ? (
          <div className="admin-task-about">
            <h4>About this task</h4>
            <p>{task.notes}</p>
          </div>
        ) : null}

        {/* The work of the task: the controls of its record, or a link to the screen of the record. */}
        <TaskActionBlock
          onChanged={() => {
            refetchTasks();
            refetchEvents();
          }}
          task={task}
        />

        {task.subject_user_id ? (
          // U33-DEC-28: a task about an account leads to that account, its messages and its file.
          <div className="admin-task-account">
            <h4>Account of this task</h4>
            <TaskAccountLinks userId={task.subject_user_id} />
          </div>
        ) : null}
      </div>

      <div className="admin-drawer-body admin-task-side">
        <div className="admin-detail-grid">
          <ReviewRow label="Task ID" value={task.id} />
          <ReviewRow label="Created" value={formatDateTime(task.created_at)} />
          <ReviewRow label="Updated" value={formatDateTime(task.updated_at)} />
          <ReviewRow label="Related object" value={task.related_object_type ? `${objectTypeLabel(task.related_object_type)} / ${task.related_object_id}` : "-"} />
          <ReviewRow label="Assigned to" value={task.assigned_admin_id ? `${task.assigned_admin_name || "An admin"}${assignedToMe ? " (you)" : ""}` : "No one"} />
        </div>

        <div className="admin-action-row">
          {sessionUser && !assignedToMe ? (
            <Button disabled={assignTask.isPending} onClick={() => changeAssignee({ assigned_admin_id: sessionUser.id })} size="sm" variant="primary">
              Assign to me
            </Button>
          ) : null}
          {task.assigned_admin_id ? (
            <Button disabled={assignTask.isPending} onClick={() => changeAssignee({ clear_assigned_admin: true })} size="sm" variant="ghost">
              Remove assignee
            </Button>
          ) : null}
        </div>
        {assignTask.error ? (
          <Banner tone="bad" title="Could not change the assignee">
            {errorMessage(assignTask.error)}
          </Banner>
        ) : null}

        <form className="admin-drawer-body" onSubmit={submitUpdate}>
          <Field label="Title">
            <input
              maxLength={255}
              onChange={(event) => setDraft((current) => ({ ...current, title: event.target.value }))}
              required
              value={draft.title}
            />
          </Field>

          <div className="grid grid-2">
            <Field label="Status">
              <select aria-label="Status" onChange={(event) => setDraft((current) => ({ ...current, status: event.target.value as AdminTaskStatusEnum }))} value={draft.status}>
                {taskStatusOptions.map((status) => (
                  <option key={status} value={status}>{labelize(status)}</option>
                ))}
              </select>
            </Field>
            <Field label="Priority">
              <select onChange={(event) => setDraft((current) => ({ ...current, priority: event.target.value as AdminTaskPriorityEnum }))} value={draft.priority}>
                {taskPriorityOptions.map((priority) => (
                  <option key={priority} value={priority}>{labelize(priority)}</option>
                ))}
              </select>
            </Field>
          </div>

          <div className="grid grid-2">
            <Field label="Type">
              <select onChange={(event) => setDraft((current) => ({ ...current, task_type: event.target.value as AdminTaskTypeEnum }))} value={draft.task_type}>
                {taskTypeOptions.map((taskType) => (
                  <option key={taskType} value={taskType}>{taskTypeLabel(taskType)}</option>
                ))}
              </select>
            </Field>
            <Field label="Due at">
              <input onChange={(event) => setDraft((current) => ({ ...current, due_at: event.target.value }))} type="datetime-local" value={draft.due_at} />
            </Field>
          </div>

          <Field label="Notes">
            <textarea
              onChange={(event) => setDraft((current) => ({ ...current, notes: event.target.value }))}
              rows={5}
              value={draft.notes}
            />
          </Field>

          {isTerminalStatus(draft.status) ? (
            <Field label="Completion note">
              <textarea
                onChange={(event) => setDraft((current) => ({ ...current, completion_note: event.target.value }))}
                placeholder="Document how this task was resolved or why it was cancelled."
                rows={3}
                value={draft.completion_note}
              />
            </Field>
          ) : null}

          {updateTask.error ? (
            <Banner tone="bad" title="Could not update task">
              {errorMessage(updateTask.error)}
            </Banner>
          ) : null}

          {pendingResolve ? (
            <Modal onClose={() => setPendingResolve(null)} title="Resolve this task?">
              <div className="admin-confirm-body">
                <Banner tone="warn" title="This only marks the task as done">
                  Resolving records that the task was checked and closes it. It does not do the work
                  itself: it will not verify an IBAN, execute a payment or change any other record.
                  Do the work first, with the action in this task. A task of an IBAN request, a
                  declaration review, a settlement calendar or a failed return closes by itself when
                  that work is done; the server refuses to close it before.
                </Banner>
                <div className="modal-foot inline-foot">
                  <Button onClick={() => setPendingResolve(null)}>Back</Button>
                  <Button onClick={confirmResolve} variant="primary">Mark as resolved</Button>
                </div>
              </div>
            </Modal>
          ) : null}

          <div className="admin-action-row">
            <Button onClick={() => quickStatus("in_progress")} size="sm" variant="ghost">Mark in progress</Button>
            <Button onClick={() => quickStatus("waiting")} size="sm" variant="ghost">Waiting</Button>
            <Button onClick={() => quickStatus("resolved")} size="sm" variant="primary">Resolve</Button>
            <Button onClick={() => quickStatus("cancelled")} size="sm" variant="danger">Cancel task</Button>
          </div>

          <div className="row gap-8">
            <Button disabled={updateTask.isPending} type="submit" variant="primary">Save changes</Button>
            <Button onClick={onClose} variant="ghost">Close</Button>
          </div>
        </form>

        <div>
          <div className="admin-dashboard-head" style={{ marginBottom: 8 }}>
            <div>
              <h4>Task event history</h4>
              <p>Append-only lifecycle evidence returned by the admin operations API.</p>
            </div>
            <Button icon="refresh" onClick={refetchEvents} size="sm" variant="ghost">Refresh</Button>
          </div>
          {eventsLoading && !events.length ? (
            <p className="muted">Loading task events...</p>
          ) : events.length ? (
            <div className="admin-task-events">
              {events.map((event) => (
                <div className="admin-task-event" key={event.id}>
                  <div>
                    <strong>{labelize(event.event_type)}</strong>
                    <span className="mono muted">{formatDateTime(event.occurred_at)}</span>
                  </div>
                  <p>{event.note || "No note."}</p>
                  <span className="muted">
                    {[taskEventStatusText(event), taskEventAssigneeText(event)].filter(Boolean).join(" · ")}
                    {" "}by {event.actor_name ? `${event.actor_name} (${labelize(event.actor_account_type)})` : labelize(event.actor_account_type)}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <Empty icon="clock" title="No task events">
              This task has no event history returned by the API.
            </Empty>
          )}
        </div>
      </div>
      </div>
    </Modal>
  );
}

function ReviewRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="admin-review-row">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
