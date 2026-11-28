import { z } from 'zod'

export const riskCategories = ['Low Risk', 'Suspicious', 'Likely Phishing'] as const
const category = z.enum(riskCategories)
const score = z.number().min(0).max(100)
const probability = z.number().min(0).max(1)
const count = z.number().int().nonnegative()
const timestamp = z.iso.datetime({ offset: true })

export const healthSchema = z.object({
  status: z.enum(['ok', 'degraded']),
  version: z.string(),
  model_ready: z.boolean(),
  history_ready: z.boolean(),
  metrics_ready: z.boolean(),
  model_version: z.string().nullable(),
})

const contribution = z.object({
  feature: z.string(),
  direction: z.enum(['increases_risk', 'decreases_risk']),
  log_odds: z.number(),
})

export const analysisSchema = z.object({
  scan_id: z.string(),
  risk_score: score,
  risk_category: category,
  explanations: z.array(z.string()).nullish(),
  top_contributing_features: z.array(contribution).nullish(),
  model_version: z.string().nullish(),
  timestamp: timestamp.nullish(),
})

export const historySchema = z.object({
  items: z.array(
    z.object({
      scan_id: z.string(),
      url_id: z.string(),
      risk_score: score,
      risk_category: category,
      model_version: z.string(),
      timestamp,
    }),
  ),
  page: count,
  page_size: z.number().int().positive(),
  total: count,
})

export const deletionSchema = z.object({ deleted_count: count })

const bin = z.object({
  lower: probability,
  upper: probability,
  count,
  mean_probability: probability.nullable(),
  observed_fraction: probability.nullable(),
})

const curve = z.object({ brier: probability, bins: z.array(bin) })
const operatingPoint = z.object({
  true_negatives: count,
  false_positives: count,
  false_negatives: count,
  true_positives: count,
  precision: probability,
  recall: probability,
  false_positive_rate: probability,
})

export const metricsSchema = z.object({
  precision: probability,
  recall: probability,
  f1: probability,
  roc_auc: probability.nullish(),
  confusion_matrix: z.tuple([z.tuple([count, count]), z.tuple([count, count])]),
  confusion_matrix_labels: z.tuple([z.literal('legitimate'), z.literal('phishing')]),
  class_counts: z.object({ legitimate: count, phishing: count }),
  false_positives: count,
  false_negatives: count,
  model_version: z.string().nullish(),
  thresholds: z
    .object({ warning: probability, likely: probability })
    .refine(({ warning, likely }) => warning < likely)
    .nullish(),
  calibration: z
    .object({
      method: z.enum(['sigmoid', 'isotonic']),
      evaluated_at: timestamp,
      method_selection: z.record(z.string(), curve),
      held_out: z.record(z.string(), curve),
      operating_points: z.object({
        likely_only: operatingPoint.optional(),
        suspicious_or_likely: operatingPoint.optional(),
      }),
    })
    .nullish(),
  evaluation_metadata: z.object({
    evaluated_at: timestamp,
    dataset_sha256: z.string(),
    classifier: z.string(),
    feature_version: z.string(),
    evaluation_split: z.literal('held_out_test'),
    baseline_score_threshold: probability,
    baseline_threshold_rule: z.literal('score > threshold'),
    test_rows: count,
  }),
})

export const emailAnalysisSchema = analysisSchema.omit({ scan_id: true })
const emailPoint = operatingPoint.extend({
  f1: probability,
  roc_auc: probability,
  confusion_matrix: z.tuple([z.tuple([count, count]), z.tuple([count, count])]),
})
const emailEvaluation = z.object({
  rows: count,
  phishing: count,
  likely_only: emailPoint,
  suspicious_or_likely: emailPoint,
  raw: curve,
  calibrated: curve,
})
export const emailMetricsSchema = z.object({
  schema_version: z.literal(1),
  model_version: z.string(),
  evaluated_at: timestamp,
  classifier: z.literal('TF-IDF logistic regression'),
  order: z.union([z.literal(1), z.literal(2)]),
  thresholds: z
    .object({ warning: probability, likely: probability })
    .refine(({ warning, likely }) => warning < likely),
  held_out: emailEvaluation,
  transfer: emailEvaluation,
  transfer_templates: count,
})
export type EmailAnalysis = z.infer<typeof emailAnalysisSchema>
export type EmailEvaluation = z.infer<typeof emailEvaluation>

export const errorSchema = z.object({ error: z.object({ code: z.string(), message: z.string() }) })

export type RiskCategory = (typeof riskCategories)[number]
export type Analysis = z.infer<typeof analysisSchema>
export type FeatureContribution = z.infer<typeof contribution>
export type HistoryEntry = z.infer<typeof historySchema>['items'][number]
export type Metrics = z.infer<typeof metricsSchema>
export type ReliabilityCurve = z.infer<typeof curve>

export type HistoryFilters = {
  risk: RiskCategory | ''
  startDate: string
  endDate: string
}
