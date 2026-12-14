// Record in the app: a short brief per camera mode, then the camera with live directions
// (timer + target band, tilt / shake / pace hints, GPS fix). The clip's pin is the phone's GPS while filming.
import { useEffect, useRef, useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { CameraView, useCameraPermissions } from 'expo-camera';
import * as Location from 'expo-location';
import { Accelerometer } from 'expo-sensors';
import type { Bounty } from './api';
import { useOrientation } from './orientation';
import RecordMiniMap from './RecordMiniMap';

export type Camera = 'car' | 'bicycle' | 'robot';
export type Recorded = {
  uri: string; durationS: number; camera: Camera;
  place: { lat: number; lng: number; source: string } | null;
};

const MIN_S = 8;      // a 5 s window needs a frame with 5 s after it, plus a little slack
const TARGET_S = 12;
const MAX_S = 20;

const MODES: { key: Camera; label: string; icon: string }[] = [
  { key: 'robot', label: 'Sidewalk robot', icon: '\u{1F916}' },
  { key: 'car', label: 'Car', icon: '\u{1F697}' },
  { key: 'bicycle', label: 'Bike', icon: '\u{1F6B2}' },
];

const BRIEF: Record<Camera, string[]> = {
  robot: [
    'Hold the phone sideways, low: about knee-to-waist height, like a delivery robot’s camera.',
    'Point it straight along the sidewalk, not at the ground.',
    'Walk at a steady, normal pace for 10–20 seconds. Crossings and busy corners are the most useful.',
    'Don’t film people up close.',
  ],
  car: [
    'Put the phone in a windshield or dashboard mount, sideways. Never hold it while driving: a passenger can film.',
    'Lens pointing straight down the road, hood at the bottom edge or just out of view.',
    'Start while moving. Intersections, merges and busy streets are the most useful.',
    'Keep recording for 10–20 seconds.',
  ],
  bicycle: [
    'Use a handlebar or chest mount, sideways. Don’t hold the phone while riding.',
    'Point it straight ahead down the lane.',
    'Ride normally for 10–20 seconds. Junctions and bike lanes next to traffic are the most useful.',
  ],
};

// What to say while recording, by elapsed seconds (used only when nothing is wrong).
function stageHint(cam: Camera, t: number): string {
  if (t < 3) return 'Recording — hold steady and keep moving forward';
  if (t < MIN_S) return cam === 'robot' ? 'Keep walking straight along the sidewalk' : 'Keep going — straight ahead';
  if (t < TARGET_S) return `Good — a few more seconds (${TARGET_S - Math.floor(t)} s)`;
  return 'Great clip length — stop any time';
}

export default function RecordScreen({ bounty, done, cancel, openHelp }: {
  bounty?: Bounty | null; done: (r: Recorded) => void; cancel: () => void; openHelp: () => void;
}) {
  const [step, setStep] = useState<'brief' | 'camera'>('brief');
  const [mode, setMode] = useState<Camera>(bounty?.camera ?? 'robot');
  const onBounty = !!bounty && bounty.camera === mode;
  useOrientation(step === 'camera' ? 'any' : 'portrait'); // record holding the phone either way
  const [camPerm, requestCamPerm] = useCameraPermissions();
  const [ready, setReady] = useState(false);
  const [recording, setRecording] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [gps, setGps] = useState<{ lat: number; lng: number; acc: number | null; speed: number | null } | null>(null);
  const [hint, setHint] = useState<{ text: string; bad: boolean } | null>(null);
  const cam = useRef<CameraView>(null);
  const recRef = useRef(false);
  const { width: sw, height: sh } = useWindowDimensions();
  const portrait = sh > sw;
  const [trail, setTrail] = useState<{ latitude: number; longitude: number }[]>([]);
  const [heading, setHeading] = useState<number | null>(null);
  const startFix = useRef<{ lat: number; lng: number } | null>(null);
  const t0 = useRef(0);
  const shake = useRef<number[]>([]);
  const tilt = useRef({ z: 0, y: 0 });

  const start = async () => {
    const c = camPerm?.granted ? camPerm : await requestCamPerm();
    if (!c.granted) {
      Alert.alert('Camera access needed', 'Allow camera access for Expo Go in Settings to record here. You can still choose a video from your library.');
      return;
    }
    const loc = await Location.requestForegroundPermissionsAsync();
    if (!loc.granted) {
      Alert.alert('No location', 'Without location the clip can’t be pinned on the map or earn rewards. You can still record and test it.');
    }
    setStep('camera');
  };

  // GPS while the camera is open: the pin, plus speed for pace hints.
  useEffect(() => {
    if (step !== 'camera') return;
    let sub: Location.LocationSubscription | null = null;
    Location.getForegroundPermissionsAsync().then(p => {
      if (!p.granted) return;
      Location.watchPositionAsync({ accuracy: Location.Accuracy.BestForNavigation, timeInterval: 1000, distanceInterval: 0 }, pos => {
        const { latitude, longitude, speed, heading: course } = pos.coords;
        setGps({ lat: latitude, lng: longitude, acc: pos.coords.accuracy, speed });
        // Direction of travel from GPS course (reliable once moving; the compass is not, with the phone sideways).
        if (speed != null && speed > 0.6 && course != null && course >= 0) setHeading(course);
        if (recRef.current) {
          setTrail(t => {
            const last = t[t.length - 1];
            const moved = !last || Math.hypot((latitude - last.latitude) * 111320, (longitude - last.longitude) * 111320 * Math.cos(latitude * Math.PI / 180)) > 2;
            return moved ? [...t, { latitude, longitude }] : t;
          });
        }
      }).then(s => { sub = s; }).catch(() => {});
    });
    return () => sub?.remove();
  }, [step]);

  // Tilt and shake from the accelerometer.
  useEffect(() => {
    if (step !== 'camera') return;
    Accelerometer.setUpdateInterval(100);
    const sub = Accelerometer.addListener(({ x, y, z }) => {
      tilt.current = { z, y };
      const m = Math.sqrt(x * x + y * y + z * z);
      shake.current.push(m);
      if (shake.current.length > 12) shake.current.shift();
    });
    return () => sub.remove();
  }, [step]);

  // Live directions, 3x a second.
  useEffect(() => {
    if (step !== 'camera') return;
    const id = setInterval(() => {
      const t = recording ? (Date.now() - t0.current) / 1000 : 0;
      if (recording) setElapsed(t);
      const { z } = tilt.current;
      const s = shake.current;
      const mean = s.reduce((a, b) => a + b, 0) / (s.length || 1);
      const sd = Math.sqrt(s.reduce((a, b) => a + (b - mean) ** 2, 0) / (s.length || 1));
      const speed = gps?.speed ?? null;
      let h: { text: string; bad: boolean };
      if (Math.abs(z) > 0.55) h = { text: 'Point the camera straight ahead — not at the ground or sky', bad: true };
      else if (sd > 0.18) h = { text: 'Hold it steadier', bad: true };
      else if (recording && mode === 'robot' && speed != null && speed > 3) h = { text: 'Too fast for a robot — walk at a normal pace', bad: true };
      else if (recording && t > 4 && speed != null && speed >= 0 && speed < 0.3) h = { text: 'Keep moving forward — moving clips work best', bad: true };
      else if (!recording && !gps) h = { text: 'Waiting for GPS… you can start, the pin comes in when it’s found', bad: false };
      else if (!recording && portrait) h = { text: 'Portrait works — sideways captures more of the road', bad: false };
      else if (!recording) h = { text: 'Looks good — tap the red button to record', bad: false };
      else h = { text: stageHint(mode, t), bad: false };
      setHint(h);
    }, 330);
    return () => clearInterval(id);
  }, [step, recording, gps, mode, portrait]);

  // First fix during the recording is the pin.
  useEffect(() => {
    if (recording && gps && !startFix.current) startFix.current = { lat: gps.lat, lng: gps.lng };
  }, [recording, gps]);

  const record = async () => {
    if (!cam.current || !ready) return;
    startFix.current = gps ? { lat: gps.lat, lng: gps.lng } : null;
    t0.current = Date.now();
    setElapsed(0);
    setTrail(gps ? [{ latitude: gps.lat, longitude: gps.lng }] : []);
    recRef.current = true;
    setRecording(true);
    try {
      const res = await cam.current.recordAsync({ maxDuration: MAX_S });
      const dur = (Date.now() - t0.current) / 1000;
      setRecording(false);
      recRef.current = false;
      if (!res?.uri) return;
      if (dur < MIN_S) {
        Alert.alert('Too short', `Record at least ${MIN_S} seconds so there is a moment with 5 seconds after it.`);
        return;
      }
      const fix = startFix.current;
      done({
        uri: res.uri, durationS: dur, camera: mode,
        place: fix ? { lat: fix.lat, lng: fix.lng, source: 'phone GPS while recording in the app' } : null,
      });
    } catch (e: any) {
      setRecording(false);
      recRef.current = false;
      Alert.alert('Recording failed', e.message);
    }
  };

  const stop = () => cam.current?.stopRecording();

  if (step === 'brief') {
    return (
      <View style={st.fill}>
        <ScrollView contentContainerStyle={st.brief}>
          <View style={st.row}>
            <Pressable onPress={cancel} style={st.ghost}><Text style={st.ghostText}>{'‹'} Back</Text></Pressable>
            <Text style={st.h1}>Record a clip</Text>
            <Pressable onPress={openHelp} style={st.ghost}><Text style={st.ghostText}>? Help</Text></Pressable>
          </View>
          {bounty ? (
            <View style={[st.bountyBox, !onBounty && { opacity: 0.55 }]}>
              <View style={st.row}>
                <Text style={st.bountyTitle}>{'\u{1F3AF}'} Bounty: {bounty.title}</Text>
                <Text style={st.bountyAmt}>+${(bounty.bonus_cents / 100).toFixed(2)}</Text>
              </View>
              <Text style={st.bountyText}>{bounty.tip}</Text>
              <Text style={st.bountyFine}>
                {onBounty
                  ? `Earns the bonus if the judge sees: ${bounty.scene_type} \u00b7 ${bounty.light} \u00b7 ${bounty.weather}. Why it matters: ${bounty.why}. Pilot estimate, payouts not live yet.`
                  : `This bounty is for ${bounty.camera === 'robot' ? 'Sidewalk robot' : 'Car'} clips \u2014 switch back to earn it.`}
              </Text>
            </View>
          ) : null}
          <Text style={st.label}>What are you filming from?</Text>
          <View style={st.modes}>
            {MODES.map(m => (
              <Pressable key={m.key} onPress={() => setMode(m.key)} style={[st.mode, mode === m.key && st.modeOn]}>
                <Text style={st.modeIcon}>{m.icon}</Text>
                <Text style={[st.modeText, mode === m.key && st.modeTextOn]}>{m.label}</Text>
              </Pressable>
            ))}
          </View>
          <Text style={st.label}>How to record</Text>
          {BRIEF[mode].map((line, i) => (
            <View key={i} style={st.tip}><Text style={st.tipNum}>{i + 1}</Text><Text style={st.tipText}>{line}</Text></View>
          ))}
          <Text style={st.note}>Live tips appear on screen while you record. Recording stops by itself at {MAX_S} seconds.</Text>
          <Text style={st.note}>{'\u{1F4F1}\u21BB'} Hold the phone upright or sideways {'\u2014'} both work. The world model uses a widescreen (16:9) window, so sideways keeps more of the road; upright clips use the middle band of the frame.</Text>
          <Pressable style={st.primary} onPress={start}><Text style={st.primaryText}>Open camera</Text></Pressable>
        </ScrollView>
      </View>
    );
  }

  const pct = Math.min(1, elapsed / MAX_S);
  return (
    <View style={st.fill}>
      <CameraView ref={cam} style={st.fill} facing="back" mode="video" mute videoQuality="1080p"
        onCameraReady={() => setReady(true)} />
      <View style={st.top}>
        <Pressable onPress={() => (recording ? stop() : setStep('brief'))} style={st.pill}>
          <Text style={st.pillText}>{recording ? 'Stop' : '‹ Back'}</Text>
        </Pressable>
        <View style={st.pill}>
          <Text style={st.pillText}>
            {onBounty ? `\u{1F3AF} ${bounty!.title} +$${(bounty!.bonus_cents / 100).toFixed(2)}` : `${MODES.find(m => m.key === mode)!.icon} ${MODES.find(m => m.key === mode)!.label}`}
          </Text>
        </View>
        <View style={st.pill}>
          <Text style={[st.pillText, { color: gps ? '#5ee39a' : '#f5c451' }]}>
            {gps ? `GPS ±${Math.round(gps.acc ?? 0)} m` : 'GPS…'}
          </Text>
        </View>
      </View>
      {recording && gps ? (
        <RecordMiniMap at={{ latitude: gps.lat, longitude: gps.lng }} heading={heading} trail={trail} mode={mode} speed={gps.speed} />
      ) : null}
      {hint && (
        <View style={[st.hint, hint.bad && st.hintBad]}><Text style={st.hintText}>{hint.text}</Text></View>
      )}
      <View style={st.bottom}>
        <View style={st.track}>
          <View style={[st.band, { left: `${(MIN_S / MAX_S) * 100}%`, width: `${((MAX_S - MIN_S) / MAX_S) * 100}%` }]} />
          <View style={[st.progress, { width: `${pct * 100}%`, backgroundColor: elapsed >= MIN_S ? '#5ee39a' : '#ff453a' }]} />
        </View>
        <Text style={st.timer}>{elapsed.toFixed(1)} s <Text style={st.timerDim}>/ {MIN_S}–{MAX_S} s</Text></Text>
        <Pressable onPress={recording ? stop : record} disabled={!ready} style={st.shutter}>
          <View style={recording ? st.shutterStop : st.shutterRec} />
        </Pressable>
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  fill: { flex: 1, backgroundColor: '#000' },
  brief: { padding: 24, paddingBottom: 40, maxWidth: 760, alignSelf: 'center', width: '100%' },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  h1: { color: '#fff', fontSize: 24, fontWeight: '800' },
  ghost: { paddingVertical: 8, paddingHorizontal: 6 },
  ghostText: { color: '#7cc4ff', fontSize: 16 },
  bountyBox: { backgroundColor: '#1d1830', borderColor: '#4b3d8a', borderWidth: 1, borderRadius: 14, padding: 14, marginTop: 14 },
  bountyTitle: { color: '#fff', fontSize: 17, fontWeight: '800', flex: 1 },
  bountyAmt: { color: '#30d158', fontSize: 20, fontWeight: '900' },
  bountyText: { color: '#e5e5ea', fontSize: 15, marginTop: 6 },
  bountyFine: { color: '#a9a3c9', fontSize: 12, marginTop: 6 },
  label: { color: '#8e8e93', fontSize: 13, fontWeight: '700', textTransform: 'uppercase', marginTop: 18, marginBottom: 8 },
  modes: { flexDirection: 'row', gap: 10 },
  mode: { flex: 1, backgroundColor: '#1c1c1e', borderRadius: 14, paddingVertical: 12, alignItems: 'center', borderWidth: 2, borderColor: 'transparent' },
  modeOn: { borderColor: '#fff' },
  modeIcon: { fontSize: 26 },
  modeText: { color: '#c7c7cc', fontSize: 15, fontWeight: '600', marginTop: 4 },
  modeTextOn: { color: '#fff' },
  tip: { flexDirection: 'row', gap: 10, marginBottom: 8, alignItems: 'flex-start' },
  tipNum: { color: '#000', backgroundColor: '#fff', width: 22, height: 22, borderRadius: 11, textAlign: 'center', fontWeight: '800', overflow: 'hidden', lineHeight: 22 },
  tipText: { color: '#e5e5ea', fontSize: 15, flex: 1 },
  note: { color: '#8e8e93', fontSize: 13, marginTop: 6 },
  primary: { backgroundColor: '#fff', borderRadius: 999, paddingVertical: 13, alignItems: 'center', marginTop: 18 },
  primaryText: { color: '#000', fontSize: 17, fontWeight: '700' },
  top: { position: 'absolute', top: 14, left: 16, right: 16, flexDirection: 'row', justifyContent: 'space-between' },
  pill: { backgroundColor: 'rgba(0,0,0,0.55)', borderRadius: 999, paddingVertical: 7, paddingHorizontal: 14 },
  pillText: { color: '#fff', fontSize: 14, fontWeight: '600' },
  hint: { position: 'absolute', top: 64, alignSelf: 'center', backgroundColor: 'rgba(0,0,0,0.65)', borderRadius: 12, paddingVertical: 9, paddingHorizontal: 16, maxWidth: '80%' },
  hintBad: { backgroundColor: 'rgba(214,120,0,0.9)' },
  hintText: { color: '#fff', fontSize: 16, fontWeight: '700', textAlign: 'center' },
  bottom: { position: 'absolute', bottom: 14, left: 24, right: 24, flexDirection: 'row', alignItems: 'center', gap: 14 },
  track: { flex: 1, height: 8, backgroundColor: 'rgba(255,255,255,0.25)', borderRadius: 4, overflow: 'hidden' },
  band: { position: 'absolute', top: 0, bottom: 0, backgroundColor: 'rgba(94,227,154,0.3)' },
  progress: { position: 'absolute', left: 0, top: 0, bottom: 0 },
  timer: { color: '#fff', fontSize: 18, fontWeight: '700', fontVariant: ['tabular-nums'], minWidth: 120 },
  timerDim: { color: '#c7c7cc', fontSize: 13, fontWeight: '500' },
  shutter: { width: 72, height: 72, borderRadius: 36, borderWidth: 4, borderColor: '#fff', alignItems: 'center', justifyContent: 'center' },
  shutterRec: { width: 54, height: 54, borderRadius: 27, backgroundColor: '#ff3b30' },
  shutterStop: { width: 28, height: 28, borderRadius: 5, backgroundColor: '#ff3b30' },
});
