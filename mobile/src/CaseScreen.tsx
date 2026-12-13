// Screen 2: poll the case, then show the side-by-side and the score.
import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';
import { useVideoPlayer, VideoView } from 'expo-video';
import { Case, getCase, media } from './api';

const STAGES: Record<string, string> = {
  queued: 'Waiting in the queue',
  describing: 'Reading the scene and the real driving',
  generating: 'FastPAN2 is predicting the next seconds',
  scoring: 'Comparing prediction with reality',
};

function SideBySide({ url }: { url: string }) {
  const player = useVideoPlayer(url, p => { p.loop = true; p.muted = true; p.play(); });
  return <VideoView player={player} style={StyleSheet.absoluteFill} contentFit="contain" nativeControls={false} />;
}

export default function CaseScreen({ id, back }: { id: string; back: () => void }) {
  const [c, setC] = useState<Case | null>(null);
  const [netErr, setNetErr] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const next = await getCase(id);
        if (!alive) return;
        setC(next);
        setNetErr(null);
        if (next.status === 'queued' || next.status === 'running') timer = setTimeout(poll, 5000);
      } catch (e: any) {
        if (!alive) return;
        setNetErr(e.message);
        timer = setTimeout(poll, 5000);
      }
    };
    poll();
    return () => { alive = false; clearTimeout(timer); };
  }, [id]);

  const done = c?.status === 'done' && c.side_by_side_url;

  return (
    <View style={st.fill}>
      {done ? <SideBySide url={media(c!.side_by_side_url)!} /> : (
        <View style={st.center}>
          {c?.status === 'failed' ? (
            <>
              <Text style={st.big}>Couldn't finish this one</Text>
              <Text style={st.sub}>{c.error}</Text>
            </>
          ) : (
            <>
              <ActivityIndicator color="#fff" size="large" />
              <Text style={st.big}>{STAGES[c?.stage ?? 'queued'] ?? 'Working'}...</Text>
              <Text style={st.sub}>Usually under two minutes. This screen updates by itself.</Text>
              {netErr ? <Text style={st.err}>Can't reach the server: {netErr}</Text> : null}
            </>
          )}
        </View>
      )}

      {done ? (
        <>
          <View style={st.labels} pointerEvents="none">
            <Text style={st.tag}>PREDICTED</Text>
            <Text style={st.tag}>REAL</Text>
          </View>
          <View style={st.scoreBox} pointerEvents="none">
            <Text style={st.score}>{c!.score}</Text>
            <Text style={st.scoreLabel}>match score</Text>
          </View>
          <Text style={st.disclaimer} pointerEvents="none">Generated illustration - not evidence, not a safety assessment.</Text>
        </>
      ) : null}

      <Pressable style={st.back} onPress={back}><Text style={st.backText}>New clip</Text></Pressable>
    </View>
  );
}

const st = StyleSheet.create({
  fill: { flex: 1, backgroundColor: '#000' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 12, padding: 32 },
  big: { color: '#fff', fontSize: 22, fontWeight: '700', textAlign: 'center' },
  sub: { color: '#c7c7cc', fontSize: 15, textAlign: 'center', maxWidth: 520 },
  err: { color: '#ff453a', fontSize: 13, textAlign: 'center' },
  labels: { position: 'absolute', top: 12, left: 0, right: 0, flexDirection: 'row' },
  tag: { flex: 1, textAlign: 'center', color: '#fff', fontSize: 12, fontWeight: '700', letterSpacing: 1.5,
    textShadowColor: '#000', textShadowRadius: 6 },
  scoreBox: { position: 'absolute', right: 20, bottom: 36, alignItems: 'center', backgroundColor: 'rgba(0,0,0,0.6)',
    borderRadius: 16, paddingVertical: 8, paddingHorizontal: 18 },
  score: { color: '#fff', fontSize: 44, fontWeight: '800' },
  scoreLabel: { color: '#c7c7cc', fontSize: 12 },
  disclaimer: { position: 'absolute', bottom: 10, left: 0, right: 0, textAlign: 'center', color: '#ffd60a', fontSize: 11 },
  back: { position: 'absolute', top: 10, left: 14, backgroundColor: 'rgba(0,0,0,0.6)', borderRadius: 999, paddingVertical: 8, paddingHorizontal: 14 },
  backText: { color: '#fff', fontSize: 15, fontWeight: '600' },
});
