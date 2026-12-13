// Street-View-style mini map shown only while recording: an animated character at your position,
// a view cone in the filming direction, and the trail you've recorded. The map turns with your heading.
import { useEffect, useRef, useState } from 'react';
import { Animated, Easing, StyleSheet, Text, View } from 'react-native';
import MapView, { Polyline } from 'react-native-maps';

type Pt = { latitude: number; longitude: number };
const CHAR: Record<string, string> = { robot: '\u{1F916}', car: '\u{1F697}', bicycle: '\u{1F6B2}' };

export default function RecordMiniMap({ at, heading, trail, mode, moving }: {
  at: Pt; heading: number | null; trail: Pt[]; mode: string; moving: boolean;
}) {
  const map = useRef<MapView>(null);
  const [bob] = useState(() => new Animated.Value(0));
  const [pulse] = useState(() => new Animated.Value(0));
  const [enter] = useState(() => new Animated.Value(0));

  useEffect(() => {
    Animated.spring(enter, { toValue: 1, friction: 6, tension: 90, useNativeDriver: true }).start();
    const p = Animated.loop(Animated.timing(pulse, { toValue: 1, duration: 1400, easing: Easing.out(Easing.quad), useNativeDriver: true }));
    p.start();
    return () => p.stop();
  }, [enter, pulse]);

  // Walk cycle only while actually moving (faster bounce on foot, gentle rumble in a car).
  useEffect(() => {
    if (!moving) { bob.stopAnimation(); bob.setValue(0); return; }
    const half = mode === 'car' ? 160 : 260;
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(bob, { toValue: 1, duration: half, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
      Animated.timing(bob, { toValue: 0, duration: half, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [moving, mode, bob]);

  // Follow like Street View: you stay in the middle, the map rotates so "ahead" is up.
  useEffect(() => {
    map.current?.animateCamera({ center: at, heading: heading ?? 0, pitch: 45, zoom: 18, altitude: 250 }, { duration: 900 });
  }, [at, heading]);

  const lift = mode === 'car' ? 2 : 6;
  return (
    <Animated.View style={[st.box, { opacity: enter, transform: [{ scale: enter.interpolate({ inputRange: [0, 1], outputRange: [0.6, 1] }) }] }]} pointerEvents="none">
      <MapView ref={map} style={StyleSheet.absoluteFill} mapType="mutedStandard"
        initialCamera={{ center: at, heading: heading ?? 0, pitch: 45, zoom: 18, altitude: 250 }}
        scrollEnabled={false} zoomEnabled={false} rotateEnabled={false} pitchEnabled={false}
        showsPointsOfInterests={false} showsCompass={false} showsScale={false} toolbarEnabled={false}>
        {trail.length > 1 ? <Polyline coordinates={trail} strokeColor="#ff453a" strokeWidth={4} lineCap="round" /> : null}
      </MapView>

      <View style={st.center}>
        <View style={st.cone} />
        <Animated.View style={[st.pulse, {
          opacity: pulse.interpolate({ inputRange: [0, 1], outputRange: [0.55, 0] }),
          transform: [{ scale: pulse.interpolate({ inputRange: [0, 1], outputRange: [0.5, 1.9] }) }],
        }]} />
        <View style={st.shadow} />
        <Animated.Text style={[st.char, { transform: [{ translateY: bob.interpolate({ inputRange: [0, 1], outputRange: [0, -lift] }) }] }]}>
          {CHAR[mode] ?? '\u{1F6B6}'}
        </Animated.Text>
      </View>

      <View style={st.badge}><View style={st.rec} /><Text style={st.badgeText}>{heading == null ? 'start moving' : 'live'}</Text></View>
    </Animated.View>
  );
}

const W = 190, H = 140;
const st = StyleSheet.create({
  box: { position: 'absolute', left: 16, bottom: 104, width: W, height: H, borderRadius: 16, overflow: 'hidden',
    borderWidth: 2, borderColor: 'rgba(255,255,255,0.85)', backgroundColor: '#222' },
  center: { position: 'absolute', left: 0, right: 0, top: 0, bottom: 0, alignItems: 'center', justifyContent: 'center' },
  // filming direction: a translucent wedge pointing "ahead" (up)
  cone: { position: 'absolute', top: H / 2 - 62, width: 0, height: 0, borderLeftWidth: 30, borderRightWidth: 30, borderBottomWidth: 56,
    borderLeftColor: 'transparent', borderRightColor: 'transparent', borderBottomColor: 'rgba(66,153,255,0.35)' },
  pulse: { position: 'absolute', width: 44, height: 44, borderRadius: 22, backgroundColor: '#4299ff' },
  shadow: { position: 'absolute', top: H / 2 + 10, width: 22, height: 7, borderRadius: 4, backgroundColor: 'rgba(0,0,0,0.35)' },
  char: { fontSize: 30, marginTop: -6 },
  badge: { position: 'absolute', top: 6, left: 6, flexDirection: 'row', alignItems: 'center', gap: 5,
    backgroundColor: 'rgba(0,0,0,0.6)', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3 },
  rec: { width: 7, height: 7, borderRadius: 4, backgroundColor: '#ff3b30' },
  badgeText: { color: '#fff', fontSize: 11, fontWeight: '700' },
});
