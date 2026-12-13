// Screen 1: pick a dashcam video, scrub, "Use this frame", upload (with location if allowed).
import { useState } from 'react';
import { ActivityIndicator, Alert, Pressable, StyleSheet, Text, View } from 'react-native';
import * as ImagePicker from 'expo-image-picker';
import * as Location from 'expo-location';
import { useVideoPlayer, VideoView } from 'expo-video';
import { createCase } from './api';

type Clip = { uri: string; name: string; type: string; durationS: number | null };

export default function PickScreen({ openCase }: { openCase: (id: string) => void }) {
  const [clip, setClip] = useState<Clip | null>(null);
  const [seconds, setSeconds] = useState<5 | 10>(5);
  const [uploading, setUploading] = useState(false);
  const player = useVideoPlayer(clip?.uri ?? null, p => { p.muted = true; });

  const pick = async () => {
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['videos'], allowsEditing: false, quality: 1 });
    if (res.canceled || !res.assets?.length) return;
    const a = res.assets[0];
    setClip({
      uri: a.uri,
      name: a.fileName || `dashcam-${Date.now()}.mov`,
      type: a.mimeType || 'video/quicktime',
      durationS: a.duration ? a.duration / 1000 : null,
    });
  };

  const useThisFrame = async () => {
    if (!clip) return;
    player.pause();
    const t0 = Math.round(player.currentTime * 100) / 100;
    const duration = clip.durationS ?? player.duration;
    if (duration && duration - t0 + 0.05 < seconds) {
      Alert.alert('Not enough footage after this frame', `Pick a frame at least ${seconds} s before the end of the clip.`);
      return;
    }
    setUploading(true);
    try {
      let lat: number | undefined, lng: number | undefined;
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.granted) {
        const pos = await Location.getCurrentPositionAsync({});
        lat = pos.coords.latitude;
        lng = pos.coords.longitude;
      }
      const id = await createCase({ ...clip, t0, seconds, source: `own footage from phone library: ${clip.name}`, camera: 'car', lat, lng });
      openCase(id);
    } catch (e: any) {
      Alert.alert('Upload failed', e.message);
    } finally {
      setUploading(false);
    }
  };

  if (!clip) {
    return (
      <View style={st.empty}>
        <Text style={st.title}>Reality Check</Text>
        <Text style={st.sub}>Pick a dashcam clip, choose a moment, and see whether the world model predicts what really happened next.</Text>
        <Pressable style={st.primary} onPress={pick}><Text style={st.primaryText}>Choose dashcam video</Text></Pressable>
        <Text style={st.fine}>Use your own footage. Generated clips are illustrations - not evidence, not a safety assessment.</Text>
      </View>
    );
  }

  return (
    <View style={st.fill}>
      <VideoView player={player} style={st.fill} nativeControls contentFit="contain" />
      <View style={st.bar}>
        <Pressable style={st.secondary} onPress={pick} disabled={uploading}><Text style={st.secondaryText}>Change video</Text></Pressable>
        <View style={st.segment}>
          {([5, 10] as const).map(n => (
            <Pressable key={n} onPress={() => setSeconds(n)} style={[st.segItem, seconds === n && st.segOn]}>
              <Text style={[st.segText, seconds === n && st.segTextOn]}>{n} s</Text>
            </Pressable>
          ))}
        </View>
        <Pressable style={[st.primary, { marginTop: 0 }]} onPress={useThisFrame} disabled={uploading}>
          {uploading ? <ActivityIndicator color="#000" /> : <Text style={st.primaryText}>Use this frame</Text>}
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
  segment: { flexDirection: 'row', backgroundColor: 'rgba(118,118,128,0.35)', borderRadius: 9, padding: 2 },
  segItem: { paddingVertical: 7, paddingHorizontal: 18, borderRadius: 7 },
  segOn: { backgroundColor: '#fff' },
  segText: { color: '#fff', fontSize: 14, fontWeight: '600' },
  segTextOn: { color: '#000' },
});
