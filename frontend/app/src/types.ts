export type Status = 'PENDING' | 'RUNNING' | 'WAITING_CONFIRMATION' | 'SUCCESS' | 'CANCELLED' | 'FAILED'
export interface Profile {
  name: string
  email: string
  demo: boolean
  model_source?: string
  mode: string
  today: string
  timezone: string
  level: string
  reminder: string
  minutes: number
  weekend: number
  direction: string
  theme: string
  preference: string
}
export interface Goal {
  id: number
  title: string
  status: string
  start: string
  minutes: number
  direction: string
  training?: TrainingPreferences | null
  analysis: Analysis
  summary: Record<string, string>
}
export interface Analysis {
  summary: string
  ability: string
  gap: string
  difficulty: string
  risks: string
  success: string
  outcome: string
  questions: string[]
}
export interface Phase {
  id: number
  title: string
  first: number
  last: number
  milestone: string
  criteria: string
  reached: boolean
}
export interface Road {
  phases: Phase[]
  weeks: string[]
}
export interface Plan extends Road {
  number: number
  reason: string
  document: { tasks: Item[] }
}
export interface Item {
  sources?: { kind: string; id: number; revision: number; title: string; summary: string }[]
  day: string
  title: string
  description: string
  minutes: number
  priority: string
  kind: string
  workout?: { exercise_id: string; sets: number; target: number; rest: number }[]
  steps: string[]
  criteria: string
}
export interface Task extends Item {
  id: number
  status: string
  actual: number
  note: string
  link: string
  revision: number
  feedback: string
  postponed_to?: string
}
export interface Point {
  minutes: number
  actual: number
  planned: number
  done: number
  checked: boolean
}
export interface Stats {
  start: string
  end: string
  day: number
  remaining: number
  planned: number
  done: number
  rate: number
  checked: number
  actual: number
  minutes: number
  delta: number
  deferred: number
  achievements: string[]
  difficulties: string[]
  series: Record<string, Point>
  weeks: { week: number; rate: number; count: number }[]
  stages: { title: string; done: number; planned: number; reached: boolean }[]
  milestones: number
}
export interface Checkin {
  id: number
  day: string
  actual: number
  difficulty: string
  completed: string
  achievement: string
  score: number
  feedback: Record<string, string>
  available: number
}
export interface Report {
  achievements: string
  problems: string
  causes: string
  growth: string
  focus: string
  adjust: boolean
  suggestion: string
  reasons: string[]
}
export interface Review {
  id: number
  run_id: number
  stats: Stats
  report: Report
  end: string
}
export interface Board {
  goal: Goal
  plan: Plan | null
  stats: Stats
  adjustments: number
  today: string
  tasks: Task[]
  week: Stats
  reviews: Review[]
  checkins: Checkin[]
  notices: { id: number; message: string; seen: boolean }[]
  versions: { number: number; reason: string; created_at: string }[]
}
export interface Diff {
  reason?: string
  strategy?: string
  added: Item[]
  removed: Item[]
  changed: { before: Item; after: Item }[]
  old_minutes: number
  new_minutes: number
}
export interface Proposal {
  id: number
  run_id: number
  status: string
  base: number
  diff: Diff
}
export interface Lesson {
  id: number
  title: string
  revision: number
  lesson: string
}
export interface Output {
  teaching_topic?: string
  conversation_id?: number
  source?: string
  references?: { id: number; title: string; revision: number }[]
  lesson?: Lesson
  gate?: string
  type?: string
  analysis?: Analysis
  questions?: string[]
  base?: number
  road?: Road
  tasks?: Item[]
  verdict?: { reason: string; passed: boolean; blocked: boolean }
  revision?: { reason: string; strategy: string; minutes: number }
  diff?: Diff
  report?: Report
  version?: number
  achievements?: string
  action?: string
  brief?: Brief
  topic?: string
  suggestions?: string[]
  exercise_id?: string | null
  week?: Period
  previous?: Period
  question?: string
  answer?: string
  propose?: boolean
  proposal_id?: number
  rejected?: boolean
  suggestion?: string
  result?: string
  generated?: number
}
export interface Step {
  id: number
  node: string
  status: Status
  message: string
  duration_ms: number
  created_at: string
}
export interface Run {
  conversation_id?: number
  id: number
  goal_id: number
  workflow_id: string
  kind: string
  status: Status
  node: string
  error: string
  output: Output
  mode: string
  created_at: string
  ended: string | null
  events?: Step[]
  tokens?: number
  calls?: {
    id: number
    model: string
    node: string
    duration_ms: number
    input_tokens: number
    output_tokens: number
    status: string
  }[]
}
export interface TrainingPreferences {
  focus: string
  gear: string
  frequency: number
  standing_only: boolean
}
export type Period = Pick<
  Stats,
  'start' | 'end' | 'rate' | 'planned' | 'done' | 'checked' | 'actual' | 'minutes'
>
export interface Exercise {
  clip?: string
  version: number
  standing: boolean
  id: string
  name: string
  english: string
  group: string
  muscle: string
  gear: string
  unit: string
  steps: string[]
  caution: string
  frames: string[]
  demo: string | null
  video: string
  video_title: string
  url: string
}
export interface SetRecord {
  id: number
  number: number
  value: number
  kg: number | null
  effort: string
}
export interface ProgressRow {
  lesson?: Lesson
  exercise_revision?: number
  task_id: number
  revision: number
  minutes: number
  priority: string
  kind: string
  name: string
  status: string
  first: string
  actual?: number
  criteria?: string
  exercise_id?: string
  gear?: string
  unit?: string
  group?: string
  target?: number
  sets?: number
  rest?: number
  done?: number
  records?: SetRecord[]
}
export interface Brief {
  goal_id: number
  title: string
  version: number
  day: string
  index: number
  week: number | null
  phase: Pick<Phase, 'title' | 'milestone' | 'first' | 'last' | 'criteria'> | null
  objective: string | null
  fitness: boolean
  recovery: boolean
  budget: number
  minutes: number
  actual: number
  checked: boolean
  rows: ProgressRow[]
  done: number
  sets: number
  total_sets: number
  next: ProgressRow | null
  upcoming: { day: string; title: string } | null
  last_set: number | null
  effort: string | null
  stopped: boolean
}
export interface TrainingSummary {
  sessions: number
  started: number
  planned: number
  sets: number
  target: number
  hard: number
  history: {
    day: string
    title: string
    status: string
    actual: number
    note: string
    rows: ProgressRow[]
  }[]
}
export interface Memory {
  confirmed: boolean
  category: string
  confidence: number
  id: number
  content: string
  source: string
  updated_at: string
}
