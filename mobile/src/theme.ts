import { StyleSheet } from 'react-native';

export const C = { bg: '#0f1115', panel: '#171a21', line: '#2a2f3a', text: '#e7e9ee', dim: '#8b93a3', accent: '#5aa9ff', ok: '#3ccf8e', bad: '#ff6b6b', warn: '#ffb648' };
export const LABEL = 'Generated illustration - not evidence, not a safety assessment.';

export const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: C.bg },
  row: { flexDirection: 'row', gap: 12 },
  panel: { backgroundColor: C.panel, borderColor: C.line, borderWidth: 1, borderRadius: 10, padding: 12 },
  h1: { color: C.text, fontSize: 18, fontWeight: '700' },
  text: { color: C.text, fontSize: 14 },
  dim: { color: C.dim, fontSize: 12 },
  warn: { color: C.warn, fontSize: 12 },
  err: { color: C.bad, fontSize: 13 },
  label: { color: C.dim, fontSize: 12, marginTop: 10, marginBottom: 4 },
  input: { backgroundColor: '#0c0e12', color: C.text, borderColor: C.line, borderWidth: 1, borderRadius: 6, paddingHorizontal: 8, paddingVertical: 7, fontSize: 14 },
  btn: { backgroundColor: C.accent, borderRadius: 6, paddingVertical: 10, paddingHorizontal: 14, alignItems: 'center' },
  btnText: { color: '#041222', fontWeight: '700', fontSize: 14 },
  ghost: { borderColor: C.line, borderWidth: 1, borderRadius: 6, paddingVertical: 8, paddingHorizontal: 12, alignItems: 'center' },
  ghostText: { color: C.text, fontSize: 13 },
  chip: { borderColor: C.line, borderWidth: 1, borderRadius: 999, paddingVertical: 5, paddingHorizontal: 12 },
  chipOn: { backgroundColor: C.accent, borderColor: C.accent },
  video: { width: '100%', aspectRatio: 16 / 9, backgroundColor: '#000', borderRadius: 8 },
});
