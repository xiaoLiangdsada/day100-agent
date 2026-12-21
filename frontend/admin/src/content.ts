import { Dumbbell, BookOpenText, Layers3, Compass, MessagesSquare, Megaphone } from 'lucide-react'

export const kinds = {
  exercise: {
    name: '训练动作',
    noun: '动作',
    icon: Dumbbell,
    hint: '管理动作库、分解图与应用内视频。已确认的训练保留原版动作。',
  },
  routine: {
    name: '训练模板',
    noun: '模板',
    icon: Layers3,
    hint: '按器械、姿势和侧重编排 A / B 训练。同一条件下优先采用排序值较小的可用模板。',
  },
  article: {
    name: '教程文章',
    noun: '教程',
    icon: BookOpenText,
    hint: '发布图文教程与常见问题，展示在 App 的「训练 → 教程」。',
  },
  direction: {
    name: '目标方向',
    noun: '方向',
    icon: Compass,
    hint: '设置新建目标时的选项和表单默认值。用户仍可创建自定义目标。',
  },
  prompt: {
    name: '助手快捷问题',
    noun: '问题',
    icon: MessagesSquare,
    hint: '为不同类型的目标配置快捷提问。点击后填入输入框，由用户确认发送。',
  },
  banner: {
    name: '首页公告',
    noun: '公告',
    icon: Megaphone,
    hint: '按用户本地日期与当前目标展示。多条公告按顺序展示，用户可逐条收起。',
  },
}
export type Kind = keyof typeof kinds
export const states = { published: '已上架', draft: '草稿', offline: '已下架', deleted: '回收站' }
export type State = keyof typeof states
export type Value = string | string[] | boolean | number | null
export type Fields = Record<string, Value>
export type Draft = { title: string; rank: number; revision: number; payload: Fields }
export type Row = Draft & {
  id: number
  key: string
  kind: Kind
  state: State
  updated_at: string
  editor: string | null
  references?: number
  warnings?: string[]
}
export type Revision = Draft & {
  state: State
  action: string
  updated_at: string
  editor: string | null
}
export type Choice = {
  key: string
  title: string
  group: string
  standing: boolean
  gear: string
  unit: string
  frames: string[]
  state: State
}
export type Options = {
  hosts: string[]
  exercises: Choice[]
  clips?: Record<string, string>
  lessons?: Record<string, string>
}
export const empty: Record<Kind, Fields> = {
  exercise: {
    english: '',
    group: '下肢',
    muscle: '',
    gear: '徒手',
    unit: '次',
    standing: false,
    steps: ['', ''],
    caution: '',
    frames: [],
    video: '',
    video_title: '',
    demo: '',
    url: '',
  },
  routine: {
    focus: '全身均衡',
    gear: '徒手',
    standing_only: false,
    variant: 'A',
    warmups: ['', ''],
    moves: [''],
    cooldown: '',
  },
  article: { body: '', category: '训练入门', cover: '', link: '' },
  direction: { summary: '', icon: 'flag', example: '', outcome: '', minutes: null },
  prompt: { scope: 'all' },
  banner: { body: '', target: '', scope: 'all', cover: '', start: null, end: null },
}
export const audiences: Record<string, string> = {
  all: '全部目标',
  fitness: '健身目标',
  general: '普通目标',
}
export const icons: Record<string, string> = {
  code: '编程',
  book: '学习',
  write: '创作',
  fitness: '健身训练',
  flag: '通用',
}
export const destinations: Record<string, string> = {
  '': '仅展示',
  '/create': '创建目标',
  '/plan': '我的计划',
  '/actions': '每日行动',
  '/review': '复盘中心',
  '/assistant': 'AI 助手',
  '/training': '今日训练',
  '/training?tab=library': '动作库',
  '/training?tab=learn': '教程文章',
  '/training?tab=history': '训练记录',
  '/settings': '个人设置',
}
export const titleLabel: Record<Kind, string> = {
  exercise: '动作名称',
  routine: '模板名称',
  direction: '方向名称',
  article: '教程标题',
  prompt: '问题内容',
  banner: '公告标题',
}
export const historyLabels: Record<string, string> = {
  seed: '初始化',
  create: '创建草稿',
  edit: '编辑',
  replace: '替换模板动作',
  publish: '上架',
  offline: '下架',
  delete: '删除',
  restore: '还原',
  revert: '恢复历史版本',
}
export const media = (path: string) => path.replace('/api/v1/media/', '/api/v1/admin/media/')
export const text = (data: Fields, key: string) => String(data[key] ?? '')
export const list = (data: Fields, key: string): string[] => (Array.isArray(data[key]) ? data[key] : [])
export const label = (group: string) => audiences[group] || icons[group] || group
export function summary(kind: Kind, p: Fields) {
  switch (kind) {
    case 'exercise':
      return [p.group, p.gear, p.muscle].join(' · ')
    case 'routine':
      return [p.focus, p.gear, p.standing_only ? '仅站姿' : '综合姿势', p.variant + ' 组'].join(' · ')
    case 'article':
      return text(p, 'category')
    case 'prompt':
      return audiences[text(p, 'scope')]
    case 'direction':
      return text(p, 'summary')
    case 'banner':
      return audiences[text(p, 'scope')] + ' · ' + destinations[text(p, 'target')]
  }
}
export const actions = { publish: '上架', offline: '下架', delete: '删除', restore: '还原' }
export type Action = keyof typeof actions
export const transitions: Record<State, Action[]> = {
  published: ['offline'],
  draft: ['publish', 'delete'],
  offline: ['publish', 'delete'],
  deleted: ['restore'],
}
