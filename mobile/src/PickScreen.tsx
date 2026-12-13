import { useEffect, useState } from 'react';
import { ActivityIndicator, Image, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import * as ImagePicker from 'expo-image-picker';
import * as Location from 'expo-location';
import { useVideoPlayer, VideoView } from 'expo-video';
import { CaseSummary, createCase, getApiUrl, health, listCases, media, setApiUrl } from './api';
import { C, s } from './theme';

type Picked = { uri: string; name: string; type: string; durationS: number | null };

function Player({ uri, onPlayer }: { uri: string; onPlayer: (p: ReturnType<typeof useVideoPlayer>) => void }) {
  const player = useVideoPlayer(uri, p => { p.muted = true; });
  useEffect(() => onPlayer(player), [player]);
  return <VideoView player={player} style={s.video} nativeControls contentFit="contain" />;
}

function Chip({ on, label, onPress }: { on: boolean; label: string; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} style={[s.chip, on && s.chipOn]}>
      <Text style={{ color: on ? '#041222' : C.text, fontSize: 13, fontWeight: on ? '700' : '400' }}>{label}</Text>
    </Pressable>
  );
}

export default function PickScreen({ openCase }: { openCase: (id: string) => void }) {
  const [clip, setClip] = useState<Picked | null>(null);
  const [player, setPlayer] = useState<ReturnType<typeof useVideoPlayer> | null>(null);
  const [t0, setT0] = useState<number | null>(null);
  const [seconds, setSeconds] = useState(5);
  const [camera, setCamera] = useState<'car' | 'bicycle'>('car');
  const [source, setSource] = useState('');
  const [useLocation, setUseLocation] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; err?: boolean } | null>(null);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [url, setUrl] = useState(getApiUrl());
  const [server, setServer] = useState<string>('checking...');

  const refresh = async () => {
    try {
      const h = await health();
      setServer(h.reactor_key ? `connected · judge ${h.judge_model}` : 'connected, but the server has no Reactor key');
      setCases(await listCases());
    } catch (e: any) {
      setServer(`cannot reach ${getApiUrl()}: ${e.message}`);
    }
  };
  useEffect(() => { refresh(); }, []);

  const pick = async () => {
    setMsg(null);
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['videos'], allowsEditing: false, quality: 1 });
    if (res.canceled || !res.assets?.length) return;
    const a = res.assets[0];
    const name = a.fileName || `dashcam-${Date.now()}.mov`;
    setClip({ uri: a.uri, name, type: a.mimeType || 'video/quicktime', durationS: a.duration ? a.duration / 1000 : null });
    setT0(null);
    if (!source) setSource(`own footage, ${name}`);
  };

  const duration = clip?.durationS ?? (player?.duration || null);
  const tooShort = t0 != null && duration != null && duration - t0 + 0.05 < seconds;

  const useFrame = () => {
    if (!player) return;
    player.pause();
    setT0(Math.round(player.currentTime * 100) / 100);
  };

  const submit = async () => {
    if (!clip || t0 == null) return;
    setBusy(true);
    setMsg({ text: 'Uploading...' });
    try {
      let lat: number | undefined, lng: number | undefined;
      if (useLocation) {
        const perm = await Location.requestForegroundPermissionsAsync();
        if (perm.granted) {
          const pos = await Location.getCurrentPositionAsync({});
          lat = pos.coords.latitude; lng = pos.coords.longitude;
        }
      }
      const id = await createCase({ ...clip, t0, seconds, source: source.trim(), camera, lat, lng });
      setMsg(null);
      openCase(id);
    } catch (e: any) {
      setMsg({ text: e.message, err: true });
    } finally {
      setBusy(false);
    }
  };

  const ready = !!clip && t0 != null && !tooShort && source.trim().length > 0 && !busy;

  return (
    <ScrollView style={s.screen} contentContainerStyle={{ padding: 14, gap: 12 }}>
      <View style={[s.row, { alignItems: 'baseline', flexWrap: 'wrap' }]}>
        <Text style={s.h1}>Dashcam Reality Check</Text>
        <Text style={s.warn}>{'Generated illustration - not evidence, not a safety assessment.'}</Text>
      </View>

      <View style={s.row}>
        <View style={[s.panel, { flex: 3 }]}>
          {clip ? <Player key={clip.uri} uri={clip.uri} onPlayer={setPlayer} /> : (
            <View style={[s.video, { alignItems: 'center', justifyContent: 'center' }]}>
              <Text style={s.dim}>Pick a dashcam video (your own footage or openly licensed).</Text>
            </View>
          )}
          <View style={[s.row, { marginTop: 10, alignItems: 'center', flexWrap: 'wrap' }]}>
            <Pressable style={s.ghost} onPress={pick}><Text style={s.ghostText}>{clip ? 'Pick another video' : 'Pick video'}</Text></Pressable>
            <Pressable style={[s.ghost, !clip && { opacity: 0.4 }]} disabled={!clip} onPress={useFrame}>
              <Text style={s.ghostText}>Use this frame</Text>
            </Pressable>
            <Text style={tooShort ? s.err : s.dim}>
              {t0 == null ? 'Scrub to the moment, then "Use this frame".'
                : tooShort ? `t0 = ${t0}s leaves less than ${seconds}s of real footage`
                : `t0 = ${t0}s (real continuation to ${(t0 + seconds).toFixed(1)}s)`}
            </Text>
          </View>
        </View>

        <View style={[s.panel, { flex: 2 }]}>
          <Text style={s.label}>Forecast length</Text>
          <View style={[s.row, { gap: 8 }]}>
            <Chip on={seconds === 5} label="5 s" onPress={() => setSeconds(5)} />
            <Chip on={seconds === 10} label="10 s" onPress={() => setSeconds(10)} />
          </View>
          <Text style={s.label}>Camera mounted on</Text>
          <View style={[s.row, { gap: 8 }]}>
            <Chip on={camera === 'car'} label="Car" onPress={() => setCamera('car')} />
            <Chip on={camera === 'bicycle'} label="Bicycle" onPress={() => setCamera('bicycle')} />
          </View>
          <Text style={s.label}>Clip source (required)</Text>
          <TextInput style={s.input} value={source} onChangeText={setSource} placeholder="own dashcam, 2026-12-10" placeholderTextColor={C.dim} />
          <Text style={s.label}>Location</Text>
          <View style={[s.row, { gap: 8 }]}>
            <Chip on={useLocation} label="Attach my location" onPress={() => setUseLocation(true)} />
            <Chip on={!useLocation} label="No location" onPress={() => setUseLocation(false)} />
          </View>
          <Pressable style={[s.btn, { marginTop: 14 }, !ready && { opacity: 0.45 }]} disabled={!ready} onPress={submit}>
            {busy ? <ActivityIndicator color="#041222" /> : <Text style={s.btnText}>Run forecast check</Text>}
          </Pressable>
          {msg && <Text style={[msg.err ? s.err : s.dim, { marginTop: 8 }]}>{msg.text}</Text>}
        </View>
      </View>

      <View style={s.panel}>
        <View style={[s.row, { justifyContent: 'space-between', alignItems: 'center' }]}>
          <Text style={s.text}>Recent cases</Text>
          <Pressable style={s.ghost} onPress={refresh}><Text style={s.ghostText}>Refresh</Text></Pressable>
        </View>
        <ScrollView horizontal style={{ marginTop: 10 }} contentContainerStyle={{ gap: 10 }}>
          {cases.map(c => (
            <Pressable key={c.id} onPress={() => openCase(c.id)} style={{ width: 190 }}>
              {c.start_url ? <Image source={{ uri: media(c.start_url)! }} style={{ width: 190, height: 107, borderRadius: 6 }} /> : null}
              <Text style={[s.text, { marginTop: 4 }]}>
                {c.score ?? '-'} <Text style={s.dim}>· {c.status}{c.tags ? ` · ${c.tags.scene_type}, ${c.tags.light}` : ''}</Text>
              </Text>
              <Text style={s.dim} numberOfLines={1}>{c.clip_name} @ {c.t0}s</Text>
            </Pressable>
          ))}
          {!cases.length && <Text style={s.dim}>No cases yet.</Text>}
        </ScrollView>
      </View>

      <View style={s.panel}>
        <Text style={s.label}>Backend URL (your computer's LAN address, port 8000)</Text>
        <View style={[s.row, { alignItems: 'center' }]}>
          <TextInput style={[s.input, { flex: 1 }]} value={url} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false} />
          <Pressable style={s.ghost} onPress={() => { setApiUrl(url); refresh(); }}><Text style={s.ghostText}>Connect</Text></Pressable>
        </View>
        <Text style={[s.dim, { marginTop: 6 }]}>{server}</Text>
      </View>
    </ScrollView>
  );
}
