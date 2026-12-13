// Rewards for training clips. PILOT: estimates only, no payouts yet - the screen says so plainly.
import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Earnings, getEarnings } from './api';
import { useOrientation } from './orientation';

const money = (c: number) => `$${(c / 100).toFixed(2)}`;
const CAM: Record<string, string> = { robot: '\u{1F916} Sidewalk', car: '\u{1F697} Car', bicycle: '\u{1F6B2} Bike' };

export default function EarningsScreen({ back, openCase, record }: {
  back: () => void; openCase: (id: string) => void; record: () => void;
}) {
  const [data, setData] = useState<Earnings | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useOrientation('portrait');

  const load = useCallback(async () => {
    setBusy(true);
    try { setData(await getEarnings()); setErr(null); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }, []);

  useEffect(() => {
    let live = true;
    const poll = () => getEarnings().then(d => { if (live) { setData(d); setErr(null); } }, e => { if (live) setErr(e.message); });
    poll();
    const id = setInterval(poll, 8000); // clips still processing turn into rewards
    return () => { live = false; clearInterval(id); };
  }, []);

  return (
    <ScrollView style={st.fill} contentContainerStyle={st.wrap}
      refreshControl={<RefreshControl refreshing={busy && !!data} onRefresh={load} tintColor="#fff" />}>
      <View style={st.row}>
        <Pressable onPress={back} style={st.ghost}><Text style={st.ghostText}>{'‹'} Back</Text></Pressable>
        <Text style={st.h1}>My rewards</Text>
        <View style={{ width: 60 }} />
      </View>

      <View style={st.pilot}>
        <Text style={st.pilotTitle}>Pilot {'—'} payouts are not live yet</Text>
        <Text style={st.pilotText}>
          These are estimated rewards for the training clips you contribute. No money is paid today, and rates may change before payouts start.
        </Text>
      </View>

      {!data && !err && <ActivityIndicator color="#fff" style={{ marginTop: 30 }} />}
      {err && <Text style={st.err}>{err}</Text>}

      {data && (
        <>
          <View style={st.cards}>
            <View style={st.card}><Text style={st.big}>{money(data.total_cents)}</Text><Text style={st.cardLabel}>estimated</Text></View>
            <View style={st.card}><Text style={st.big}>{data.clips}</Text><Text style={st.cardLabel}>clips uploaded</Text></View>
            <View style={st.card}><Text style={st.big}>{data.processing}</Text><Text style={st.cardLabel}>processing</Text></View>
          </View>

          <Text style={st.label}>How rewards work</Text>
          {data.rates.map(r => (
            <View key={r.key} style={st.rate}><Text style={st.rateText}>{r.label}</Text><Text style={st.rateAmt}>+{money(r.cents)}</Text></View>
          ))}
          <Text style={st.note}>
            Bounties on the dashboard add an extra bonus when the judge confirms your clip matches the scenario.{' '}
            The most valuable clips are the ones the world model gets wrong {'—'} that{'’'}s what training needs. Clips need a location and must process successfully. Up to {data.daily_cap} clips a day count.
          </Text>

          <Text style={st.label}>Your clips</Text>
          {data.items.length === 0 && (
            <View style={st.emptyBox}>
              <Text style={st.emptyText}>No clips yet. Record one to start.</Text>
              <Pressable style={st.primary} onPress={record}><Text style={st.primaryText}>Record a clip</Text></Pressable>
            </View>
          )}
          {data.items.map(it => (
            <Pressable key={it.case_id} style={st.item} onPress={() => openCase(it.case_id)}>
              <View style={{ flex: 1 }}>
                <Text style={st.itemTitle}>
                  {CAM[it.camera] ?? it.camera}{it.where ? ` · ${it.where}` : ''}{it.score != null ? ` · score ${it.score}` : ''}
                </Text>
                <Text style={st.itemSub}>{new Date(it.created * 1000).toLocaleString()}</Text>
                {it.lines.map((l, i) => <Text key={i} style={st.itemLine}>{l}</Text>)}
              </View>
              <Text style={[st.itemAmt, it.status !== 'earned' && st.itemAmtDim]}>
                {it.status === 'processing' ? 'processing…' : it.status === 'earned' ? `+${money(it.cents)}` : 'not accepted'}
              </Text>
            </Pressable>
          ))}
        </>
      )}
    </ScrollView>
  );
}

const st = StyleSheet.create({
  fill: { flex: 1, backgroundColor: '#000' },
  wrap: { padding: 24, paddingBottom: 48, maxWidth: 820, alignSelf: 'center', width: '100%' },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  h1: { color: '#fff', fontSize: 24, fontWeight: '800' },
  ghost: { paddingVertical: 8, paddingHorizontal: 6, width: 60 },
  ghostText: { color: '#7cc4ff', fontSize: 16 },
  pilot: { backgroundColor: '#2c2414', borderColor: '#6b5320', borderWidth: 1, borderRadius: 12, padding: 14, marginTop: 14 },
  pilotTitle: { color: '#f5c451', fontSize: 15, fontWeight: '800' },
  pilotText: { color: '#e5dcc3', fontSize: 14, marginTop: 4 },
  err: { color: '#ff6b6b', marginTop: 20 },
  cards: { flexDirection: 'row', gap: 10, marginTop: 16 },
  card: { flex: 1, backgroundColor: '#1c1c1e', borderRadius: 14, padding: 14, alignItems: 'center' },
  big: { color: '#fff', fontSize: 28, fontWeight: '800', fontVariant: ['tabular-nums'] },
  cardLabel: { color: '#8e8e93', fontSize: 13, marginTop: 2 },
  label: { color: '#8e8e93', fontSize: 13, fontWeight: '700', textTransform: 'uppercase', marginTop: 22, marginBottom: 8 },
  rate: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 7, borderBottomColor: '#2c2c2e', borderBottomWidth: 1 },
  rateText: { color: '#e5e5ea', fontSize: 15, flex: 1 },
  rateAmt: { color: '#5ee39a', fontSize: 15, fontWeight: '700' },
  note: { color: '#8e8e93', fontSize: 13, marginTop: 10 },
  emptyBox: { backgroundColor: '#1c1c1e', borderRadius: 14, padding: 18, alignItems: 'center' },
  emptyText: { color: '#c7c7cc', fontSize: 15 },
  primary: { backgroundColor: '#fff', borderRadius: 999, paddingVertical: 11, paddingHorizontal: 22, marginTop: 12 },
  primaryText: { color: '#000', fontSize: 16, fontWeight: '700' },
  item: { flexDirection: 'row', backgroundColor: '#1c1c1e', borderRadius: 12, padding: 14, marginBottom: 8, gap: 12, alignItems: 'center' },
  itemTitle: { color: '#fff', fontSize: 15, fontWeight: '700' },
  itemSub: { color: '#8e8e93', fontSize: 12, marginTop: 2, marginBottom: 4 },
  itemLine: { color: '#c7c7cc', fontSize: 13 },
  itemAmt: { color: '#5ee39a', fontSize: 17, fontWeight: '800' },
  itemAmtDim: { color: '#8e8e93', fontSize: 14, fontWeight: '600' },
});
