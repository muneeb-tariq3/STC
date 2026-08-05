export type ClassValue = string | number | false | null | undefined
export type Classes = readonly ClassValue[]

export function cn(...inputs: Classes): string {
  let result = ''
  for (const value of inputs) {
    if (!value && value !== 0) continue
    const part = typeof value === 'string' ? value : String(value)
    if (result) result += ' '
    result += part
  }
  return result
}
