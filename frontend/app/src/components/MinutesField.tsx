export function MinutesField({
  name = 'minutes',
  value,
  label = '每日可投入时间（分钟）',
  allowZero = false,
}: {
  name?: string
  value: number
  label?: string
  allowZero?: boolean
}) {
  const choices = new Set([
    5, 10, 15, 20, 24, 25, 30, 35, 40, 45, 50, 55, 60, 75, 90, 105, 120, 150, 180, 210, 240, 300, 360,
    420, 480, 540, 600, 660, 720,
  ])
  if (allowZero) choices.add(0)
  if (Number.isInteger(value) && value >= 5 && value <= 720) choices.add(value)
  return (
    <label>
      {label}
      <select name={name} defaultValue={value} required>
        {[...choices]
          .sort((a, b) => a - b)
          .map((n) => (
            <option key={n} value={n}>
              {n === 0
                ? '不安排任务'
                : n < 60
                  ? n + ' 分钟'
                  : Math.floor(n / 60) + ' 小时' + (n % 60 ? ' ' + (n % 60) + ' 分钟' : '')}
            </option>
          ))}
      </select>
    </label>
  )
}
