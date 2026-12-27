import { z } from "zod";

/**
 * Zod v4 validation schemas for AG-UI Server-Sent Events emitted by FastAPI.
 * Covers standardized AG-UI lifecycle events plus MigrateForge wave/cost/HITL payloads.
 */

export const CitationSchema = z.object({
  id: z.string(),
  source_title: z.string(),
  section: z.string().optional(),
  relevance_score: z.number().min(0).max(1),
  old_api: z.string().optional(),
  new_api: z.string().optional(),
  excerpt: z.string(),
});

export type BreakingChangeCitation = z.infer<typeof CitationSchema>;

const BaseAguiEventSchema = z.object({
  id: z.string(),
  timestamp: z.string(),
  run_id: z.string(),
  wave_index: z.number().int().nonnegative().optional(),
});

export const RunStartedEventSchema = BaseAguiEventSchema.extend({
  type: z.literal("RUN_STARTED"),
  title: z.string(),
  track: z.string(),
  fast_model: z.string().optional(),
  coding_model: z.string().optional(),
  restricted_fallback_applied: z.boolean().optional(),
});

export const StepStartedEventSchema = BaseAguiEventSchema.extend({
  type: z.literal("STEP_STARTED"),
  step_name: z.string(),
  message: z.string(),
});

export const StepFinishedEventSchema = BaseAguiEventSchema.extend({
  type: z.literal("STEP_FINISHED"),
  step_name: z.string(),
  duration_ms: z.number().nonnegative().optional(),
  summary: z.string(),
  citations: z.array(CitationSchema).optional(),
});

export const ToolCallStartEventSchema = BaseAguiEventSchema.extend({
  type: z.literal("TOOL_CALL_START"),
  tool_name: z.string(),
  server: z.string().optional(),
  arguments_summary: z.string(),
});

export const ToolCallResultEventSchema = BaseAguiEventSchema.extend({
  type: z.literal("TOOL_CALL_RESULT"),
  tool_name: z.string(),
  status: z.enum(["ok", "warn", "error"]),
  result_summary: z.string(),
  citations: z.array(CitationSchema).optional(),
});

export const StateDeltaEventSchema = BaseAguiEventSchema.extend({
  type: z.literal("STATE_DELTA"),
  wave_status: z
    .enum([
      "pending",
      "migrating",
      "verified",
      "awaiting_hitl",
      "degraded",
      "rejected",
    ])
    .optional(),
  remaining_ast_violations: z.number().int().nonnegative().optional(),
  summary: z.string(),
});

export const CostUpdateEventSchema = BaseAguiEventSchema.extend({
  type: z.literal("COST_UPDATE"),
  provider: z.string(),
  model: z.string(),
  role: z.enum(["fast", "coding"]),
  input_tokens: z.number().int().nonnegative(),
  output_tokens: z.number().int().nonnegative(),
  cached_tokens: z.number().int().nonnegative().optional(),
  delta_usd: z.number().nonnegative(),
  cumulative_usd: z.number().nonnegative(),
});

export const HitlInterruptEventSchema = BaseAguiEventSchema.extend({
  type: z.literal("HITL_INTERRUPT"),
  wave_index: z.number().int().nonnegative(),
  wave_title: z.string(),
  remaining_ast_violations: z.number().int().nonnegative(),
  tests_passed: z.boolean(),
  wave_cost_usd: z.number().nonnegative(),
  message: z.string(),
});

export const RunFinishedEventSchema = BaseAguiEventSchema.extend({
  type: z.literal("RUN_FINISHED"),
  status: z.enum(["completed", "aborted", "degraded"]),
  summary: z.string(),
  total_cost_usd: z.number().nonnegative().optional(),
});

export const RunErrorEventSchema = BaseAguiEventSchema.extend({
  type: z.literal("RUN_ERROR"),
  error_code: z.string().optional(),
  message: z.string(),
});

export const AguiEventSchema = z.discriminatedUnion("type", [
  RunStartedEventSchema,
  StepStartedEventSchema,
  StepFinishedEventSchema,
  ToolCallStartEventSchema,
  ToolCallResultEventSchema,
  StateDeltaEventSchema,
  CostUpdateEventSchema,
  HitlInterruptEventSchema,
  RunFinishedEventSchema,
  RunErrorEventSchema,
]);

export type AguiEvent = z.infer<typeof AguiEventSchema>;

export function parseAguiEvent(raw: unknown): AguiEvent | null {
  const result = AguiEventSchema.safeParse(raw);
  if (result.success) {
    return result.data;
  }
  return null;
}

export function parseAguiEventJson(payload: string): AguiEvent | null {
  try {
    const parsed: unknown = JSON.parse(payload);
    return parseAguiEvent(parsed);
  } catch {
    return null;
  }
}
