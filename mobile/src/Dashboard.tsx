// Home dashboard: dollars earned (pilot estimates), today's progress, clip stats, recent checks, and the main actions.
import { useEffect, useState } from 'react';
import { Linking, Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { Bounty, Earnings, getBounties, getEarnings, liveMapUrl } from './api';

const money = (c: number) => `$${(c / 100).toFixed(2)}`;
const CAM_ICON: Record<string, string> = { robot: '\u{1F916}', car: '\u{1F697}', bicycle: '\u{1F6B2}' };
const scoreColor = (s: number | null) => (s == null ? '#8e8e93' : s >= 75 ? '#30d158' : s >= 50 ? '#ffd60a' : '#ff453a');

const COND_ICON = (b: Bounty) => (b.light === 'night' ? '\u{1F319}' : b.weather === 'rain' ? '\u{1F327}' : b.weather === 'fog' ? '\u{1F32B}' : '\u2600\uFE0F');

export default function Dashboard({ record, upload, openEarnings, openCase, openHelp }: {
  record: (b?: Bounty) => void; upload: () => void; openEarnings: () => void; openCase: (id: string) => void; openHelp: () => void;
}) {
  const [data, setData] = useState<Earnings | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [bounties, setBounties] = useState<Bounty[]>([]);
  const { width, height } = useWindowDimensions();
  const wide = width > height;

  useEffect(() => {
    let live = true;
    const poll = () => {
      getEarnings().then(d => { if (live) { setData(d); setErr(null); } }, e => { if (live) setErr(e.message); });
      getBounties().then(b => { if (live) setBounties(b); }, () => {});
    };
    poll();
    const id = setInterval(poll, 8000);
    return () => { live = false; clearInterval(id); };
  }, []);

  const s = data?.summary;
  const capPct = data ? Math.min(1, (s?.today_clips ?? 0) / data.daily_cap) : 0;

  return (
    <ScrollView style={st.fill} contentContainerStyle={st.wrap}>
      <View style={st.head}>
        <Text style={st.brand}>Reality Check</Text>
        <Pressable style={st.helpBtn} onPress={openHelp}><Text style={st.helpText}>? Help</Text></Pressable>
      </View>

      <View style={[st.grid, !wide && { flexDirection: 'column' }]}>
        <Pressable style={[st.card, st.earnCard, !wide && st.noFlex]} onPress={openEarnings}>
          <Text style={st.cardLabel}>Total earned</Text>
          <Text style={st.earn}>{data ? money(data.total_cents) : '—'}</Text>
          <Text style={st.earnSub}>{s ? `+${money(s.today_cents)} today` : ' '}</Text>
          <Text style={st.pilot}>Pilot estimate {'·'} payouts not live yet {'›'}</Text>
        </Pressable>

        <View style={[st.statCol, !wide && st.noFlex]}>
          <View style={[st.statRow, !wide && { flexWrap: 'wrap' }]}>
            <View style={[st.card, !wide && st.half]}><Text style={st.stat}>{data?.clips ?? '—'}</Text><Text style={st.cardLabel}>clips</Text></View>
            <View style={[st.card, !wide && st.half]}><Text style={st.stat}>{s?.accepted ?? '—'}</Text><Text style={st.cardLabel}>accepted</Text></View>
            <View style={[st.card, !wide && st.half]}>
              <Text style={[st.stat, { color: scoreColor(s?.avg_score ?? null) }]}>{s?.avg_score ?? '—'}</Text>
              <Text style={st.cardLabel}>avg score</Text>
            </View>
            <View style={[st.card, !wide && st.half]}><Text style={[st.stat, { color: '#ff9f0a' }]}>{s?.hard_cases ?? '—'}</Text><Text style={st.cardLabel}>model missed</Text></View>
          </View>
          <View style={st.card}>
            <View style={st.rowBetween}>
              <Text style={st.cardLabel}>Today</Text>
              <Text style={st.cardLabel}>{s?.today_clips ?? 0} / {data?.daily_cap ?? 20} paid clips</Text>
            </View>
            <View style={st.track}><View style={[st.fillBar, { width: `${capPct * 100}%` }]} /></View>
            {data && data.processing > 0 ? <Text style={st.processing}>{data.processing} clip{data.processing === 1 ? '' : 's'} being checked{'…'}</Text> : null}
          </View>
        </View>
      </View>

      <View style={[st.actions, !wide && { flexDirection: 'column' }]}>
        <Pressable style={[st.action, st.rec, !wide && st.noFlex]} onPress={() => record()}>
          <Text style={st.actionIcon}>{'⏺'}</Text>
          <View><Text style={st.actionText}>Record now</Text><Text style={st.actionSub}>live directions on screen</Text></View>
        </Pressable>
        <Pressable style={[st.action, !wide && st.noFlex]} onPress={upload}>
          <Text style={st.actionIcon}>{'\u{1F39E}'}</Text>
          <View><Text style={st.actionText}>Upload a video</Text><Text style={st.actionSub}>from your library</Text></View>
        </Pressable>
        <Pressable style={[st.action, !wide && st.noFlex]} onPress={() => Linking.openURL(liveMapUrl)}>
          <Text style={st.actionIcon}>{'\u{1F5FA}'}</Text>
          <View><Text style={st.actionText}>SF live map</Text><Text style={st.actionSub}>see every pin</Text></View>
        </Pressable>
      </View>

      {bounties.length > 0 ? (
        <>
          <View style={st.rowBetween}>
            <Text style={st.h2}>{'\u{1F3AF}'} Bounties</Text>
            {wide ? <Text style={st.bountyHint}>What the model needs most {'\u00b7'} extra reward when the judge confirms the scene</Text> : null}
          </View>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 12 }}>
            {bounties.map(b => (
              <Pressable key={b.id} style={st.bounty} onPress={() => record(b)}>
                <View style={st.rowBetween}>
                  <Text style={st.bountyIcon}>{b.camera === 'robot' ? '\u{1F916}' : '\u{1F697}'} {COND_ICON(b)}</Text>
                  <Text style={st.bountyAmt}>+${(b.bonus_cents / 100).toFixed(2)}</Text>
                </View>
                <Text style={st.bountyTitle} numberOfLines={2}>{b.title}</Text>
                <Text style={st.bountyWhy} numberOfLines={1}>{b.camera === 'robot' ? 'Sidewalk robot' : 'Car'} {'\u00b7'} {b.why}</Text>
                <Text style={st.bountyGo}>Record this {'\u203A'}</Text>
              </Pressable>
            ))}
          </ScrollView>
        </>
      ) : null}

      <View style={st.rowBetween}>
        <Text style={st.h2}>Recent checks</Text>
        {data && data.items.length > 0 ? <Pressable onPress={openEarnings}><Text style={st.link}>See all {'›'}</Text></Pressable> : null}
      </View>
      {err ? <Text style={st.err}>{err}</Text> : null}
      {data && data.items.length === 0 ? (
        <Text style={st.empty}>No clips yet. Record a street, sidewalk or drive {'—'} each accepted clip earns a reward, and clips the model gets wrong earn more.</Text>
      ) : null}
      {data?.items.slice(0, 5).map(it => (
        <Pressable key={it.case_id} style={st.item} onPress={() => openCase(it.case_id)}>
          <Text style={st.itemIcon}>{CAM_ICON[it.camera] ?? '\u{1F3A5}'}</Text>
          <View style={{ flex: 1 }}>
            <Text style={st.itemTitle} numberOfLines={1}>{it.where || 'Clip'} </Text>
            <Text style={st.itemSub}>{new Date(it.created * 1000).toLocaleString()}</Text>
          </View>
          <View style={[st.scorePill, { borderColor: scoreColor(it.score) }]}>
            <Text style={[st.scorePillText, { color: scoreColor(it.score) }]}>{it.score ?? '…'}</Text>
          </View>
          <Text style={[st.itemAmt, it.status !== 'earned' && st.itemDim]}>
            {it.status === 'earned' ? `+${money(it.cents)}` : it.status === 'processing' ? 'checking…' : '$0.00'}
          </Text>
        </Pressable>
      ))}
      <Text style={st.fine}>Use your own footage. Generated clips are illustrations {'—'} not evidence, not a safety assessment.</Text>
    </ScrollView>
  );
}

const st = StyleSheet.create({
  fill: { flex: 1, backgroundColor: '#000' },
  wrap: { padding: 20, paddingBottom: 40, gap: 12 },
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  brand: { color: '#fff', fontSize: 26, fontWeight: '800' },
  helpBtn: { backgroundColor: '#1c1c1e', borderRadius: 999, paddingVertical: 7, paddingHorizontal: 14 },
  helpText: { color: '#fff', fontSize: 15, fontWeight: '600' },
  grid: { flexDirection: 'row', gap: 12 },
  card: { flex: 1, backgroundColor: '#1c1c1e', borderRadius: 16, padding: 14 },
  earnCard: { flex: 0.9, backgroundColor: '#0f2a1c', borderColor: '#1f6b43', borderWidth: 1, justifyContent: 'center' },
  cardLabel: { color: '#8e8e93', fontSize: 13, fontWeight: '600' },
  earn: { color: '#30d158', fontSize: 44, fontWeight: '900', fontVariant: ['tabular-nums'], marginTop: 2 },
  earnSub: { color: '#c7f5d9', fontSize: 15, fontWeight: '700' },
  pilot: { color: '#8fb8a0', fontSize: 12, marginTop: 8 },
  statCol: { flex: 1.4, gap: 12 },
  statRow: { flexDirection: 'row', gap: 12 },
  half: { flexBasis: '46%', flexGrow: 1 },
  noFlex: { flex: 0 },
  stat: { color: '#fff', fontSize: 26, fontWeight: '800', fontVariant: ['tabular-nums'] },
  rowBetween: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  track: { height: 8, backgroundColor: '#2c2c2e', borderRadius: 4, overflow: 'hidden', marginTop: 8 },
  fillBar: { height: 8, backgroundColor: '#30d158' },
  processing: { color: '#ffd60a', fontSize: 13, marginTop: 6 },
  actions: { flexDirection: 'row', gap: 12 },
  action: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#1c1c1e', borderRadius: 16, padding: 14 },
  rec: { backgroundColor: '#3a1210', borderColor: '#ff453a', borderWidth: 1 },
  actionIcon: { fontSize: 26, color: '#ff453a' },
  actionText: { color: '#fff', fontSize: 17, fontWeight: '800' },
  actionSub: { color: '#8e8e93', fontSize: 12 },
  h2: { color: '#fff', fontSize: 18, fontWeight: '800', marginTop: 4 },
  link: { color: '#7cc4ff', fontSize: 15 },
  err: { color: '#ff6b6b' },
  empty: { color: '#8e8e93', fontSize: 15 },
  item: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#1c1c1e', borderRadius: 14, padding: 12 },
  itemIcon: { fontSize: 22 },
  itemTitle: { color: '#fff', fontSize: 15, fontWeight: '700' },
  itemSub: { color: '#8e8e93', fontSize: 12 },
  scorePill: { borderWidth: 2, borderRadius: 999, minWidth: 44, paddingVertical: 3, alignItems: 'center' },
  scorePillText: { fontSize: 15, fontWeight: '800' },
  itemAmt: { color: '#30d158', fontSize: 17, fontWeight: '800', minWidth: 78, textAlign: 'right' },
  itemDim: { color: '#8e8e93', fontSize: 14, fontWeight: '600' },
  bountyHint: { color: '#8e8e93', fontSize: 12, flexShrink: 1, textAlign: 'right', marginLeft: 12 },
  bounty: { width: 230, backgroundColor: '#1d1830', borderColor: '#4b3d8a', borderWidth: 1, borderRadius: 16, padding: 14 },
  bountyIcon: { fontSize: 18 },
  bountyAmt: { color: '#30d158', fontSize: 18, fontWeight: '900' },
  bountyTitle: { color: '#fff', fontSize: 16, fontWeight: '800', marginTop: 6 },
  bountyWhy: { color: '#a9a3c9', fontSize: 12, marginTop: 2 },
  bountyGo: { color: '#b9a8ff', fontSize: 13, fontWeight: '700', marginTop: 8 },
  fine: { color: '#636366', fontSize: 12, textAlign: 'center', marginTop: 8 },
});
