/** This marker and the disconnected preview are excluded from production. */
export function createMockAdapter() {
  return { enabled: true, marker: 'M01_DEV_UI_MOCK_ONLY' }
}
