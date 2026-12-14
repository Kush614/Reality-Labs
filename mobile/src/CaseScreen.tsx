// Screen 2: poll the case, show the side-by-side and the score, where it was filmed, and "what if" replays.
import { useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Animated, Linking, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import MapView, { Marker } from 'react-native-maps';
import { useVideoPlayer, VideoView } from 'expo-video';
import { Case, EarnItem, Earnings, getCase, getEarnings, inSF, liveMapUrl, media, startWhatIfs, Variant } from './api';
import { useOrientation } from './orientation';

const STAGES: Record<string, string> = {
  queued: 'Waiting in the queue',
  describing: 'Reading the scene and the real driving',
  generating: 'FastPAN2 is predicting the next seconds',
  scoring: 'Comparing prediction with reality',
};

// Same wording as the backend's default actions: explicit timing makes the replays actually differ.
const CAR_PRESETS = [
  { title: 'Brake at 1 s', action: 'begins braking firmly at 1 second and stops by 3 seconds' },
  { title: 'Brake at 2 s', action: 'begins braking firmly at 2 seconds and stops by 4 seconds' },
  { title: 'Change lane left', action: 'steers smoothly into the left lane starting at 1 second and keeps going' },
];
const ROBOT_PRESETS = [
  { title: 'Stop at 1 s', action: 'stops at 1 second and stays stopped until the end' },
  { title: 'Crawl from 1 s', action: 'slows to a crawl at 1 second and keeps creeping forward' },
  { title: 'Veer right', action: 'veers to the right edge of the sidewalk starting at 1 second and keeps going' },
];
const ALL_PRESETS = [...CAR_PRESETS, ...ROBOT_PRESETS];
const titleOf = (action: string) => ALL_PRESETS.find(p => p.action === action)?.title ?? action;

const OUTCOME_COLOR: Record<string, string> = { clear: '#30d158', close: '#ffd60a', contact: '#ff453a' };
const SOURCE_TEXT: Record<string, string> = {
  'video file': 'from the location saved in the video',
  'photos library': "from the video's location in Photos",
  'phone location at upload': 'where the phone was at upload (not read from the video)',
  'dataset GPS': "from the dataset's GPS",
  'Mapillary photo GPS': "from the photo's GPS",
};
const TERMINAL = ['done', 'failed'];

function Loop({ url, aspect }: { url: string; aspect: number }) {
  const player = useVideoPlayer(url, p => { p.loop = true; p.muted = true; p.play(); });
  return <VideoView player={player} style={{ width: '100%', aspectRatio: aspect, backgroundColor: '#000' }} contentFit="contain" nativeControls={false} />;
}

function Labels({ names }: { names: string[] }) {
  return (
    <View style={st.labels} pointerEvents="none">
      {names.map((n, i) => <Text key={i} style={st.tag} numberOfLines={1}>{n}</Text>)}
    </View>
  );
}

// Shown once the check is done: what this clip earned (pilot estimate) and the new total.
function Reward({ id, openDashboard }: { id: string; openDashboard: () => void }) {
  const [e, setE] = useState<Earnings | null>(null);
  const [pop] = useState(() => new Animated.Value(0));
  useEffect(() => {
    let live = true;
    getEarnings().then(d => { if (live) setE(d); }, () => {});
    return () => { live = false; };
  }, [id]);
  const it: EarnItem | undefined = e?.items.find(i => i.case_id === id);
  useEffect(() => {
    if (it) Animated.spring(pop, { toValue: 1, friction: 5, tension: 80, useNativeDriver: true }).start();
  }, [it, pop]);
  if (!e || !it) return null; // uploaded before rewards existed, or from another phone
  const earned = it.status === 'earned';
  return (
    <Animated.View style={[st.reward, !earned && st.rewardNo, { opacity: pop, transform: [{ scale: pop.interpolate({ inputRange: [0, 1], outputRange: [0.85, 1] }) }] }]}>
      <View style={{ flex: 1 }}>
        <Text style={st.rewardLabel}>{earned ? 'You earned' : 'No reward for this clip'}</Text>
        {earned ? <Text style={st.rewardAmt}>+${(it.cents / 100).toFixed(2)}</Text> : null}
        {it.lines.map((l, i) => <Text key={i} style={st.rewardLine}>{l}</Text>)}
        <Text style={st.rewardPilot}>Pilot estimate {'\u00b7'} payouts are not live yet</Text>
      </View>
      <Pressable style={st.rewardBtn} onPress={openDashboard}>
        <Text style={st.rewardTotal}>${(e.total_cents / 100).toFixed(2)}</Text>
        <Text style={st.rewardTotalLabel}>total {'\u203A'}</Text>
      </Pressable>
    </Animated.View>
  );
}

export default function CaseScreen({ id, back }: { id: string; back: () => void }) {
  const [c, setC] = useState<Case | null>(null);
  useOrientation('any'); // side by side reads best sideways, but follows the phone
  const [netErr, setNetErr] = useState<string | null>(null);
  const [poll, setPoll] = useState(0);              // bump to restart polling after starting what-ifs
  const [chosen, setChosen] = useState<boolean[]>([true, true, true]);
  const [event, setEvent] = useState('');
  const [starting, setStarting] = useState(false);
  const [editing, setEditing] = useState(false);    // show the form again after a finished run
  const [playing, setPlaying] = useState<string | null>(null); // one what-if on its own, else all side by side

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const next = await getCase(id);
        if (!alive) return;
        setC(next);
        setNetErr(null);
        const busy = next.status === 'queued' || next.status === 'running' ||
          Object.values(next.variants).some(v => !TERMINAL.includes(v.status)) ||
          (Object.keys(next.variants).filter(k => k.startsWith('cf')).length > 1 && !next.cf_stack_url &&
            Object.entries(next.variants).filter(([k, v]) => k.startsWith('cf') && v.status === 'done').length > 1);
        if (busy) timer = setTimeout(tick, 5000);
      } catch (e: any) {
        if (!alive) return;
        setNetErr(e.message);
        timer = setTimeout(tick, 5000);
      }
    };
    tick();
    return () => { alive = false; clearTimeout(timer); };
  }, [id, poll]);

  if (!c || c.status !== 'done' || !c.side_by_side_url) {
    return (
      <View style={st.fill}>
        <View style={st.center}>
          {c?.status === 'failed' ? (
            <>
              <Text style={st.big}>{"Couldn't finish this one"}</Text>
              <Text style={st.sub}>{c.error}</Text>
            </>
          ) : (
            <>
              <ActivityIndicator color="#fff" size="large" />
              <Text style={st.big}>{STAGES[c?.stage ?? 'queued'] ?? 'Working'}...</Text>
              <Text style={st.sub}>Usually under a minute. Your reward shows here when the check is done.</Text>
              {netErr ? <Text style={st.err}>{`Can't reach the server: ${netErr}`}</Text> : null}
            </>
          )}
        </View>
        <Pressable style={st.back} onPress={back}><Text style={st.backText}>Dashboard</Text></Pressable>
      </View>
    );
  }

  const whatIfs = Object.entries(c.variants).filter(([k]) => k.startsWith('cf')).sort(([a], [b]) => a.localeCompare(b));
  const running = whatIfs.some(([, v]) => !TERMINAL.includes(v.status));
  const doneIfs = whatIfs.filter(([, v]) => v.status === 'done');
  const showForm = editing || whatIfs.length === 0;
  const single = playing ? c.variants[playing] : null;
  const stackUrl = doneIfs.length === 1 ? doneIfs[0][1].video_url : c.cf_stack_url;

  const PRESETS = c.camera === 'robot' ? ROBOT_PRESETS : CAR_PRESETS;
  const run = async () => {
    const actions = PRESETS.filter((_, i) => chosen[i]).map(p => p.action);
    if (!actions.length) return;
    setStarting(true);
    try {
      await startWhatIfs(c.id, actions, event);
      setEditing(false);
      setPlaying(null);
      setPoll(n => n + 1);
    } catch (e: any) {
      Alert.alert('Could not start the what-ifs', e.message);
    } finally {
      setStarting(false);
    }
  };

  return (
    <View style={st.fill}>
      <ScrollView contentContainerStyle={{ paddingBottom: 30 }}>
        <View style={{ paddingTop: 50 }}>
          <Loop url={media(c.side_by_side_url)!} aspect={2496 / 704} />
          <Labels names={['PREDICTED', 'REAL']} />
          <View style={st.scoreBox} pointerEvents="none">
            <Text style={st.score}>{c.score}</Text>
            <Text style={st.scoreLabel}>match score</Text>
          </View>
        </View>
        <Text style={st.disclaimer}>Generated illustration - not evidence, not a safety assessment.</Text>
        <Reward id={c.id} openDashboard={back} />

        <View style={st.section}>
          <Text style={st.h2}>Where it was filmed</Text>
          {c.lat != null && c.lng != null ? (
            <>
              <Text style={st.sub2}>{SOURCE_TEXT[c.location_source ?? ''] ?? c.location_source} · {c.lat.toFixed(5)}, {c.lng.toFixed(5)}</Text>
              {c.map_context && !c.map_context.error ? (
                <Text style={st.sub2}>
                  OpenStreetMap: {c.map_context.on_footway ? 'on a footway' : c.map_context.nearest_road ? `${c.map_context.nearest_road} road` : 'no road within 30 m'}
                  {c.map_context.crossing_within_m != null ? ` · crossing ${Math.round(c.map_context.crossing_within_m)} m away` : ''}
                </Text>
              ) : null}
              <MapView
                style={st.map}
                initialRegion={{ latitude: c.lat, longitude: c.lng, latitudeDelta: 0.01, longitudeDelta: 0.01 }}
                scrollEnabled={false} zoomEnabled={false} rotateEnabled={false} pitchEnabled={false}>
                <Marker coordinate={{ latitude: c.lat, longitude: c.lng }} title={`Score ${c.score}`} />
              </MapView>
            </>
          ) : <Text style={st.sub2}>No location: the video had none saved, and none was added.</Text>}
          {inSF(c.lat, c.lng) ? (
            <Pressable onPress={() => Linking.openURL(`${liveMapUrl}?case=${c.id}`)} style={st.secondary}>
              <Text style={st.secondaryText}>On the SF live map: open it</Text>
            </Pressable>
          ) : null}
        </View>

        <View style={st.section}>
          <Text style={st.h2}>What if?</Text>
          <Text style={st.sub2}>Same start frame and seed; only what your {c.camera === 'robot' ? 'robot' : 'car'} does changes. Illustration - not a prediction of what would have happened.</Text>

          {showForm ? (
            <>
              <View style={st.chips}>
                {PRESETS.map((p, i) => (
                  <Pressable key={p.title} onPress={() => setChosen(ch => ch.map((v, j) => (j === i ? !v : v)))}
                    style={[st.chip, chosen[i] && st.chipOn]}>
                    <Text style={[st.chipText, chosen[i] && st.chipTextOn]}>{p.title}</Text>
                  </Pressable>
                ))}
              </View>
              <TextInput
                style={st.input} value={event} onChangeText={setEvent}
                placeholder="Optional: something else happens, e.g. a car cuts across from the right at 2 seconds"
                placeholderTextColor="#8e8e93" />
              <Pressable style={[st.primary, (!chosen.some(Boolean) || starting) && { opacity: 0.4 }]}
                disabled={!chosen.some(Boolean) || starting} onPress={run}>
                {starting ? <ActivityIndicator color="#000" /> : <Text style={st.primaryText}>Run what-ifs</Text>}
              </Pressable>
            </>
          ) : (
            <>
              {c.cf_event ? <Text style={st.sub2}>In every replay: {c.cf_event}</Text> : null}
              {!running && (single?.video_url || stackUrl) ? (
                <View style={{ marginTop: 10 }}>
                  {single?.video_url
                    ? <Loop key={playing!} url={media(single.video_url)!} aspect={1248 / 704} />
                    : <Loop key={stackUrl!} url={media(stackUrl)!} aspect={(1248 * doneIfs.length) / 704} />}
                  <Labels names={single ? [titleOf(single.label)] : doneIfs.map(([, v]) => titleOf(v.label))} />
                </View>
              ) : null}
              {whatIfs.map(([k, v]) => <Row key={k} v={v} active={playing === k}
                onPress={() => v.status === 'done' && setPlaying(playing === k ? null : k)} />)}
              {running ? <Text style={st.sub2}>Each replay takes about a minute; they run three at a time.</Text> : (
                <Pressable style={st.secondary} onPress={() => setEditing(true)}>
                  <Text style={st.secondaryText}>Try different what-ifs</Text>
                </Pressable>
              )}
            </>
          )}
        </View>
      </ScrollView>
      <Pressable style={st.back} onPress={back}><Text style={st.backText}>Dashboard</Text></Pressable>
    </View>
  );
}

function Row({ v, active, onPress }: { v: Variant; active: boolean; onPress: () => void }) {
  const done = v.status === 'done';
  return (
    <Pressable onPress={onPress} style={[st.row, active && { borderColor: '#fff' }]}>
      <View style={{ flex: 1 }}>
        <Text style={st.rowTitle}>{titleOf(v.label)}{done ? '  ·  tap to play alone' : ''}</Text>
        <Text style={st.sub2} numberOfLines={2}>
          {v.status === 'failed' ? v.error : done ? v.outcome_note : `${v.status}${v.gen_status ? ` · ${v.gen_status}` : ''}...`}
        </Text>
      </View>
      {done && v.outcome ? (
        <Text style={[st.badge, { color: OUTCOME_COLOR[v.outcome] ?? '#fff', borderColor: OUTCOME_COLOR[v.outcome] ?? '#fff' }]}>
          {v.outcome.toUpperCase()}
        </Text>
      ) : !TERMINAL.includes(v.status) ? <ActivityIndicator color="#fff" /> : null}
    </Pressable>
  );
}

const st = StyleSheet.create({
  fill: { flex: 1, backgroundColor: '#000' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 12, padding: 32 },
  big: { color: '#fff', fontSize: 22, fontWeight: '700', textAlign: 'center' },
  sub: { color: '#c7c7cc', fontSize: 15, textAlign: 'center', maxWidth: 520 },
  sub2: { color: '#8e8e93', fontSize: 13, marginTop: 4 },
  err: { color: '#ff453a', fontSize: 13, textAlign: 'center' },
  h2: { color: '#fff', fontSize: 20, fontWeight: '700' },
  section: { paddingHorizontal: 20, paddingTop: 22 },
  labels: { position: 'absolute', top: 8, left: 0, right: 0, flexDirection: 'row' },
  tag: { flex: 1, textAlign: 'center', color: '#fff', fontSize: 12, fontWeight: '700', letterSpacing: 1.2,
    textShadowColor: '#000', textShadowRadius: 6, paddingHorizontal: 4 },
  scoreBox: { position: 'absolute', right: 16, bottom: 10, alignItems: 'center', backgroundColor: 'rgba(0,0,0,0.65)',
    borderRadius: 14, paddingVertical: 6, paddingHorizontal: 16 },
  score: { color: '#fff', fontSize: 38, fontWeight: '800' },
  scoreLabel: { color: '#c7c7cc', fontSize: 11 },
  disclaimer: { textAlign: 'center', color: '#ffd60a', fontSize: 11, marginTop: 6 },
  map: { height: 170, borderRadius: 12, marginTop: 10 },
  chips: { flexDirection: 'row', gap: 8, marginTop: 12, flexWrap: 'wrap' },
  chip: { borderRadius: 999, borderWidth: 1, borderColor: '#48484a', paddingVertical: 8, paddingHorizontal: 16 },
  chipOn: { backgroundColor: '#fff', borderColor: '#fff' },
  chipText: { color: '#fff', fontSize: 14, fontWeight: '600' },
  chipTextOn: { color: '#000' },
  input: { marginTop: 12, borderRadius: 10, backgroundColor: '#1c1c1e', color: '#fff', paddingHorizontal: 14, paddingVertical: 11, fontSize: 15 },
  primary: { alignSelf: 'flex-start', backgroundColor: '#fff', borderRadius: 999, paddingVertical: 12, paddingHorizontal: 24, marginTop: 12, minWidth: 150, alignItems: 'center' },
  primaryText: { color: '#000', fontSize: 16, fontWeight: '700' },
  secondary: { alignSelf: 'flex-start', paddingVertical: 12 },
  secondaryText: { color: '#0a84ff', fontSize: 15, fontWeight: '600' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, marginTop: 10, padding: 12, borderRadius: 12,
    backgroundColor: '#1c1c1e', borderWidth: 1, borderColor: '#1c1c1e' },
  rowTitle: { color: '#fff', fontSize: 16, fontWeight: '600' },
  badge: { fontSize: 12, fontWeight: '800', letterSpacing: 1, borderWidth: 1, borderRadius: 6, paddingVertical: 3, paddingHorizontal: 8, overflow: 'hidden' },
  back: { position: 'absolute', top: 8, left: 14, backgroundColor: 'rgba(0,0,0,0.7)', borderRadius: 999, paddingVertical: 8, paddingHorizontal: 14 },
  backText: { color: '#fff', fontSize: 15, fontWeight: '600' },
  reward: { flexDirection: 'row', alignItems: 'center', gap: 14, marginHorizontal: 20, marginTop: 14, padding: 16, borderRadius: 16,
    backgroundColor: '#0f2a1c', borderColor: '#1f6b43', borderWidth: 1 },
  rewardNo: { backgroundColor: '#1c1c1e', borderColor: '#3a3a3c' },
  rewardLabel: { color: '#c7f5d9', fontSize: 14, fontWeight: '700' },
  rewardAmt: { color: '#30d158', fontSize: 40, fontWeight: '900', fontVariant: ['tabular-nums'] },
  rewardLine: { color: '#d1d1d6', fontSize: 13 },
  rewardPilot: { color: '#8fb8a0', fontSize: 12, marginTop: 6 },
  rewardBtn: { alignItems: 'center', backgroundColor: 'rgba(255,255,255,0.08)', borderRadius: 14, paddingVertical: 12, paddingHorizontal: 18 },
  rewardTotal: { color: '#fff', fontSize: 24, fontWeight: '800', fontVariant: ['tabular-nums'] },
  rewardTotalLabel: { color: '#8e8e93', fontSize: 13 },
});
