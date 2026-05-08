/* sdk/typescript/src/cost.ts */
/* Cost calculation by model */

const MODEL_PRICING: Record<string, { input: number; output: number }> = {
  'gpt-4o': { input: 0.000005, output: 0.000015 },
  'gpt-4-turbo': { input: 0.00001, output: 0.00003 },
  'gpt-3.5-turbo': { input: 0.0000005, output: 0.0000015 },
  'claude-3-5-sonnet': { input: 0.000003, output: 0.000015 },
  'claude-3-opus': { input: 0.000015, output: 0.000075 },
  'claude-3-haiku': { input: 0.00000025, output: 0.00000125 },
  'gemini-1.5-pro': { input: 0.00000125, output: 0.000005 },
  'gemini-1.5-flash': { input: 0.00000007, output: 0.00000035 },
}

export function calculateCost(modelName: string, tokensIn: number, tokensOut: number): number | null {
  const pricing = MODEL_PRICING[modelName.toLowerCase()]
  if (!pricing) return null
  return tokensIn * pricing.input + tokensOut * pricing.output
}

export function isKnownModel(modelName: string): boolean {
  return modelName.toLowerCase() in MODEL_PRICING
}
