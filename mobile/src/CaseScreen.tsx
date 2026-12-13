import { useEffect, useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { useVideoPlayer, VideoView } from 'expo-video';
import { Case, getCase, media } from './api';
import { C, LABEL, s } from './theme';

function Clip({ url }: { url: string }) {
  const player = useVideoPlayer(url, p => { p.loop = true; p.muted = true; p.play(); });
  return <VideoView player={player} style={[s.video, { aspectRatio: 2496 / 704 }]} nativeControls contentFit="contain" />;
}

const OUTCOME: Record<string, string> = { clear: C.ok, close: C.warn, contact: C.bad };

export default function CaseScreen({ id, back }: { id: string; back: () => void }) {
  const [c, setC] = useState<Case | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const next = await getCase(id);
        if (!alive) return;
        setC(next); setErr(null);
        const busy = ['queued', 'running'].includes(next.status) ||
          Object.values(next.variants).some(v => !['done', 'failed'].includes(v.status));
        if (busy) timer = setTimeout(poll, 5000);
      } catch (e: any) {
        if (!alive) return;
        setErr(e.message);
        timer = setTimeout(poll, 5000);
      }
    };
    poll();
    return () => { alive = false; clearTimeout(timer); };
  }, [id]);

  const f = c?.variants.forecast;
  const extras = Object.entries(c?.variants || {}).filter(([k]) => k !== 'forecast').sort();

  return (
    <ScrollView style={s.screen} contentContainerStyle={{ padding: 14, gap: 12 }}>
      <View style={[s.row, { alignItems: 'center', justifyContent: 'space-between' }]}>
        <Pressable style={s.ghost} onPress={back}><Text style={s.ghostText}>‹ Back</Text></Pressable>
        <Text style={s.dim} numberOfLines={1}>
          {c ? `${c.clip_name} @ ${c.t0}s for ${c.seconds}s${c.tags ? ` · ${c.tags.scene_type} · ${c.tags.light} · ${c.tags.weather}` : ''}` : id}
        </Text>
      </View>
      {err && <Text style={s.err}>{err}</Text>}

      <View style={[s.panel, s.row, { alignItems: 'center', justifyContent: 'space-between' }]}>
        <View style={{ flex: 1 }}>
          {!c ? <Text style={s.dim}>Loading...</Text>
            : c.status === 'failed' ? <Text style={s.err}>Failed: {c.error}</Text>
            : c.status === 'done' ? <Text style={{ color: C.ok }}>Done</Text>
            : <Text style={s.dim}>{c.stage}{f?.gen_status ? ` · FastPAN2: ${f.gen_status}` : ''}... (checking every 5 s)</Text>}
          {c?.halted ? <Text style={s.err}>{c.halted}</Text> : null}
          {c?.ego_action ? <Text style={[s.dim, { marginTop: 6 }]}>Ego action given to the model: {c.ego_action}</Text> : null}
        </View>
        <View style={{ alignItems: 'flex-end' }}>
          <Text style={{ color: C.text, fontSize: 48, fontWeight: '800' }}>{c?.score ?? '-'}</Text>
          <Text style={s.dim}>forecast score</Text>
        </View>
      </View>

      <View style={s.panel}>
        <View style={s.row}>
          <Text style={[s.text, { flex: 1 }]}>Predicted <Text style={s.dim}>(FastPAN2)</Text></Text>
          <Text style={[s.text, { flex: 1 }]}>Real <Text style={s.dim}>(what happened)</Text></Text>
        </View>
        {c?.side_by_side_url ? <View style={{ marginTop: 8 }}><Clip url={media(c.side_by_side_url)!} /></View>
          : <Text style={[s.dim, { marginTop: 8 }]}>The side-by-side appears when the forecast is scored.</Text>}
        <Text style={[s.warn, { marginTop: 6 }]}>{LABEL}</Text>
      </View>

      {c?.table ? (
        <View style={s.panel}>
          <Text style={s.text}>Where prediction and reality diverged</Text>
          {c.table.map(r => (
            <View key={r.question} style={[s.row, { paddingVertical: 6, borderBottomColor: C.line, borderBottomWidth: 1 }]}>
              <Text style={{ width: 18, color: r.skipped ? C.dim : r.match ? C.ok : C.bad }}>{r.skipped ? '-' : r.match ? '✓' : '✗'}</Text>
              <Text style={[s.dim, { width: 150 }]}>{r.question.replace(/_/g, ' ')}</Text>
              <Text style={[s.text, { flex: 1 }]}>{r.predicted}</Text>
              <Text style={[s.text, { flex: 1 }]}>{r.real}</Text>
            </View>
          ))}
        </View>
      ) : null}

      {extras.length ? (
        <View style={s.panel}>
          <Text style={s.text}>Counterfactuals and scenarios</Text>
          <Text style={s.warn}>Illustration - not a prediction of what would have happened.</Text>
          {extras.map(([k, v]) => (
            <View key={k} style={{ marginTop: 10 }}>
              <Text style={s.text}>
                {v.label}{'  '}
                {v.outcome ? <Text style={{ color: OUTCOME[v.outcome] || C.dim, fontWeight: '700' }}>{v.outcome}</Text> : null}
              </Text>
              <Text style={s.dim}>{v.status === 'failed' ? v.error : v.status === 'done' ? v.outcome_note : `${v.status}...`}</Text>
            </View>
          ))}
        </View>
      ) : null}
    </ScrollView>
  );
}
