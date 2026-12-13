// Home + preview: record in the app or pick a video, scrub, "Use this frame", upload (with location if allowed).
import { useEffect, useState } from 'react';
import { Alert, Linking, Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { File as FsFile, Paths } from 'expo-file-system';
import * as ImagePicker from 'expo-image-picker';
import * as Location from 'expo-location';
import * as MediaLibrary from 'expo-media-library';
import { useVideoPlayer, VideoView } from 'expo-video';
import { contributorId, createCase, Earnings, getEarnings, liveMapUrl } from './api';
import type { Recorded } from './RecordScreen';

type Place = { lat: number; lng: number; source: string } | null;
type Clip = { uri: string; name: string; type: string; durationS: number | null; assetId: string | null; place?: Place; recorded?: boolean };
type Camera = 'car' | 'bicycle' | 'robot';
const CAMERAS: { key: Camera; label: string }[] = [
  { key: 'car', label: 'Car' }, { key: 'bicycle', label: 'Bike' }, { key: 'robot', label: 'Robot' },
];

// Where the clip was FILMED, not where the phone is now. 1) The video's location in Photos.
// 2) The server also reads the location saved inside the file, and that wins if present.
// 3) Only if neither exists, ask before using the phone's current position.
async function filmedAt(clip: Clip): Promise<Place> {
  if (clip.recorded) return clip.place ?? null; // GPS taken while recording in the app
  if (clip.assetId) {
    try {
      const perm = await MediaLibrary.requestPermissionsAsync(false, ['video']);
      if (perm.granted) {
        const loc = await new MediaLibrary.Asset(clip.assetId).getLocation();
        if (loc) return { lat: loc.latitude, lng: loc.longitude, source: 'photos library' };
      }
    } catch {}
  }
  const useNow = await new Promise<boolean>(resolve =>
    Alert.alert(
      'No location saved with this video',
      'If the server finds one inside the file it will use that. Otherwise, pin it where you are now? Only do this if you are where it was filmed.',
      [{ text: 'No pin', style: 'cancel', onPress: () => resolve(false) },
       { text: 'Use where I am now', onPress: () => resolve(true) }],
    ));
  if (!useNow) return null;
  const perm = await Location.requestForegroundPermissionsAsync();
  if (!perm.granted) return null;
  const pos = await Location.getCurrentPositionAsync({});
  return { lat: pos.coords.latitude, lng: pos.coords.longitude, source: 'phone location at upload' };
}

// One-time consent: footage is processed privately; only the score and the generated clip are public.
const consentFile = () => new FsFile(Paths.document, 'reality-check-consent-v1.txt');
const hasConsent = () => { try { return consentFile().exists; } catch { return false; } };
const saveConsent = () => { try { const f = consentFile(); if (!f.exists) f.create(); } catch {} };

export default function PickScreen({ openCase, recorded, clearRecorded, openRecord, openEarnings, openHelp }: {
  openCase: (id: string) => void; recorded: Recorded | null; clearRecorded: () => void;
  openRecord: () => void; openEarnings: () => void; openHelp: () => void;
}) {
  const [clip, setClip] = useState<Clip | null>(() => recorded && {
    uri: recorded.uri, name: `recorded-${Date.now()}.mov`, type: 'video/quicktime', durationS: recorded.durationS,
    assetId: null, place: recorded.place, recorded: true,
  });
  const [earn, setEarn] = useState<Earnings | null>(null);
  const [seconds, setSeconds] = useState<5 | 10>(5);
  const [camera, setCamera] = useState<Camera>(recorded?.camera ?? 'car');
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState<string | null>(null);
  const [askConsent, setAskConsent] = useState(false);
  const player = useVideoPlayer(clip?.uri ?? null, p => { p.muted = true; });

  // A clip just recorded in the app was handed over at mount (see useState below); clear it from the parent once taken.
  useEffect(() => {
    if (recorded) clearRecorded();
  }, [recorded, clearRecorded]);

  useEffect(() => {
    if (clip) return;
    getEarnings().then(setEarn).catch(() => {});
  }, [clip]);

  const pick = async () => {
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['videos'], allowsEditing: false, quality: 1 });
    if (res.canceled || !res.assets?.length) return;
    const a = res.assets[0];
    setClip({
      uri: a.uri,
      name: a.fileName || `dashcam-${Date.now()}.mov`,
      type: a.mimeType || 'video/quicktime',
      durationS: a.duration ? a.duration / 1000 : null,
      assetId: a.assetId ?? null,
    });
  };

  const submitFrame = async () => {
    if (!clip) return;
    if (!hasConsent()) { setAskConsent(true); return; }
    player.pause();
    const t0 = Math.round(player.currentTime * 100) / 100;
    const duration = clip.durationS ?? player.duration;
    if (duration && duration - t0 + 0.05 < seconds) {
      Alert.alert('Not enough footage after this frame', `Pick a frame at least ${seconds} s before the end of the clip.`);
      return;
    }
    setUploading(true);
    try {
      setProgress('Finding where it was filmed...');
      const place = await filmedAt(clip);
      setProgress('Uploading 0%');
      const id = await createCase({
        uri: clip.uri, type: clip.type, t0, seconds, camera,
        source: clip.recorded ? 'own footage recorded in the Reality Check app' : `own footage from phone library: ${clip.name}`,
        contributor: await contributorId(),
        lat: place?.lat, lng: place?.lng, locationSource: place?.source,
        onProgress: f => setProgress(`Uploading ${Math.round(f * 100)}%`),
      });
      openCase(id);
    } catch (e: any) {
      Alert.alert('Upload failed', e.message);
    } finally {
      setUploading(false);
      setProgress(null);
    }
  };


  const consent = (
    <Modal visible={askConsent} transparent animationType="fade" supportedOrientations={['landscape']}>
      <View style={st.modalBg}>
        <View style={st.modal}>
          <Text style={st.modalTitle}>Before you upload</Text>
          <Text style={st.modalText}>{'\u2022'} Your clip is processed privately on the Reality Check server and is never shown on the public map.</Text>
          <Text style={st.modalText}>{'\u2022'} The public live map shows only a pin where it was filmed, the score, and the AI-generated clip.</Text>
          <Text style={st.modalText}>{'\u2022'} {"Only upload footage you filmed yourself in public places. Don't film people up close."}</Text>
          <View style={{ flexDirection: 'row', gap: 12, marginTop: 14, justifyContent: 'flex-end' }}>
            <Pressable style={st.secondary} onPress={() => setAskConsent(false)}><Text style={st.secondaryText}>Not now</Text></Pressable>
            <Pressable style={[st.primary, { marginTop: 0 }]} onPress={() => { saveConsent(); setAskConsent(false); submitFrame(); }}>
              <Text style={st.primaryText}>I agree, upload</Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );

  if (!clip) {
    return (
      <View style={st.empty}>
        <Pressable style={st.helpBtn} onPress={openHelp}><Text style={st.helpText}>? Help</Text></Pressable>
        <Text style={st.title}>Reality Check</Text>
        <Text style={st.sub}>Film the street from a car, a bike or at sidewalk-robot height. A world model predicts what happens next; your clip shows what really did. Clips it gets wrong help train it {'\u2014'} and earn rewards.</Text>
        <View style={st.actions}>
          <Pressable style={[st.bigBtn, st.bigBtnRec]} onPress={openRecord}>
            <Text style={st.bigIcon}>{'\u23FA'}</Text><Text style={st.bigBtnText}>Record now</Text><Text style={st.bigBtnSub}>with live directions</Text>
          </Pressable>
          <Pressable style={st.bigBtn} onPress={pick}>
            <Text style={st.bigIcon}>{'\u{1F39E}'}</Text><Text style={st.bigBtnText}>Upload a video</Text><Text style={st.bigBtnSub}>from your library</Text>
          </Pressable>
          <Pressable style={st.bigBtn} onPress={openEarnings}>
            <Text style={st.bigIcon}>{'\u{1F4B5}'}</Text>
            <Text style={st.bigBtnText}>{earn ? `$${(earn.total_cents / 100).toFixed(2)}` : 'My rewards'}</Text>
            <Text style={st.bigBtnSub}>{earn ? `${earn.clips} clip${earn.clips === 1 ? '' : 's'} \u00b7 pilot estimate` : 'pilot \u00b7 estimates'}</Text>
          </Pressable>
        </View>
        <Pressable style={st.secondary} onPress={() => Linking.openURL(liveMapUrl)}><Text style={st.secondaryText}>Open the SF live map {'\u203A'}</Text></Pressable>
        <Text style={st.fine}>Use your own footage. Generated clips are illustrations - not evidence, not a safety assessment.</Text>
      </View>
    );
  }

  return (
    <View style={st.fill}>
      {consent}
      <VideoView player={player} style={st.fill} nativeControls contentFit="contain" />
      <View style={st.bar}>
        <Pressable style={st.secondary} onPress={() => setClip(null)} disabled={uploading}><Text style={st.secondaryText}>{'\u2039'} Home</Text></Pressable>
        <View style={st.segment}>
          {([5, 10] as const).map(n => (
            <Pressable key={n} onPress={() => setSeconds(n)} style={[st.segItem, seconds === n && st.segOn]}>
              <Text style={[st.segText, seconds === n && st.segTextOn]}>{n} s</Text>
            </Pressable>
          ))}
        </View>
        <View style={st.segment}>
          {CAMERAS.map(cam => (
            <Pressable key={cam.key} onPress={() => setCamera(cam.key)} style={[st.segItem, camera === cam.key && st.segOn]}>
              <Text style={[st.segText, camera === cam.key && st.segTextOn]}>{cam.label}</Text>
            </Pressable>
          ))}
        </View>
        <Pressable style={[st.primary, { marginTop: 0 }]} onPress={submitFrame} disabled={uploading}>
          {uploading ? <Text style={st.primaryText}>{progress ?? '...'}</Text> : <Text style={st.primaryText}>Use this frame</Text>}
        </Pressable>
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  fill: { flex: 1, backgroundColor: '#000' },
  empty: { flex: 1, backgroundColor: '#000', alignItems: 'center', justifyContent: 'center', padding: 32, gap: 14 },
  title: { color: '#fff', fontSize: 34, fontWeight: '800' },
  sub: { color: '#c7c7cc', fontSize: 16, textAlign: 'center', maxWidth: 520 },
  fine: { color: '#8e8e93', fontSize: 12, textAlign: 'center', maxWidth: 520 },
  bar: { position: 'absolute', left: 0, right: 0, bottom: 0, paddingHorizontal: 20, paddingVertical: 12,
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', backgroundColor: 'rgba(0,0,0,0.6)' },
  primary: { backgroundColor: '#fff', borderRadius: 999, paddingVertical: 12, paddingHorizontal: 22, marginTop: 6, minWidth: 150, alignItems: 'center' },
  primaryText: { color: '#000', fontSize: 16, fontWeight: '700' },
  secondary: { paddingVertical: 10, paddingHorizontal: 14 },
  secondaryText: { color: '#fff', fontSize: 15 },
  modalBg: { flex: 1, backgroundColor: 'rgba(0,0,0,0.7)', alignItems: 'center', justifyContent: 'center' },
  modal: { backgroundColor: '#1c1c1e', borderRadius: 16, padding: 22, maxWidth: 560, gap: 6 },
  modalTitle: { color: '#fff', fontSize: 20, fontWeight: '700', marginBottom: 6 },
  modalText: { color: '#d1d1d6', fontSize: 15 },
  segment: { flexDirection: 'row', backgroundColor: 'rgba(118,118,128,0.35)', borderRadius: 9, padding: 2 },
  segItem: { paddingVertical: 7, paddingHorizontal: 14, borderRadius: 7 },
  segOn: { backgroundColor: '#fff' },
  segText: { color: '#fff', fontSize: 14, fontWeight: '600' },
  segTextOn: { color: '#000' },
  actions: { flexDirection: 'row', gap: 12, marginTop: 6 },
  bigBtn: { backgroundColor: '#1c1c1e', borderRadius: 18, paddingVertical: 16, paddingHorizontal: 18, alignItems: 'center', minWidth: 170 },
  bigBtnRec: { backgroundColor: '#3a1210', borderColor: '#ff453a', borderWidth: 1 },
  bigIcon: { fontSize: 26, color: '#ff453a' },
  bigBtnText: { color: '#fff', fontSize: 17, fontWeight: '800', marginTop: 4 },
  bigBtnSub: { color: '#8e8e93', fontSize: 12, marginTop: 2 },
  helpBtn: { position: 'absolute', top: 14, right: 20, backgroundColor: '#1c1c1e', borderRadius: 999, paddingVertical: 7, paddingHorizontal: 14 },
  helpText: { color: '#fff', fontSize: 15, fontWeight: '600' },
});
