// Street-View-style mini map shown only while recording: an animated character at your position,
// a view cone in the filming direction, and the trail you've recorded. Heading-up, and it zooms to the
// terrain you're moving through: close in on a sidewalk, wider the faster you drive.
// Tap to resize (small / medium / large / tucked away), drag to move it anywhere on screen.
import { useEffect, useRef, useState } from 'react';
import { Animated, Easing, PanResponder, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import MapView, { Polyline } from 'react-native-maps';

type Pt = { latitude: number; longitude: number };
const CHAR: Record<string, string> = { robot: '\u{1F916}', car: '\u{1F697}', bicycle: '\u{1F6B2}' };
const SIZES = [{ w: 104, h: 80 }, { w: 148, h: 112 }, { w: 208, h: 156 }];
const TUCKED = 52;

// Zoom/pitch for the "terrain": walking pace sees the curb and crosswalk, driving sees blocks ahead.
function viewFor(mode: string, speed: number | null) {
  const v = speed != null && speed > 0 ? speed : 0;
  if (mode === 'robot') return { zoom: 19, pitch: 55 };
  if (mode === 'bicycle') return { zoom: v > 6 ? 17.5 : 18.2, pitch: 50 };
  return { zoom: v > 20 ? 15.3 : v > 12 ? 16 : v > 5 ? 16.8 : 17.5, pitch: 42 };
}

export default function RecordMiniMap({ at, heading, trail, mode, speed }: {
  at: Pt; heading: number | null; trail: Pt[]; mode: string; speed: number | null;
}) {
  const map = useRef<MapView>(null);
  const { width: sw, height: sh } = useWindowDimensions();
  const [size, setSize] = useState(0); // 0..2 = map sizes, 3 = tucked away
  const [hint, setHint] = useState(true);
  const [bob] = useState(() => new Animated.Value(0));
  const [pulse] = useState(() => new Animated.Value(0));
  const [enter] = useState(() => new Animated.Value(0));
  const [pos] = useState(() => new Animated.ValueXY({ x: 0, y: 0 }));
  const moving = speed != null && speed > 0.4;

  const tucked = size === 3;
  const box = tucked ? { w: TUCKED, h: TUCKED } : SIZES[size];

  // Drag anywhere; a short touch without movement is a tap = next size. Kept inside the screen.
  const [pan] = useState(() => PanResponder.create({
    onStartShouldSetPanResponder: () => true,
    onPanResponderGrant: () => { pos.extractOffset(); },
    onPanResponderMove: Animated.event([null, { dx: pos.x, dy: pos.y }], { useNativeDriver: false }),
    onPanResponderRelease: (_, g) => {
      pos.flattenOffset();
      if (Math.abs(g.dx) < 6 && Math.abs(g.dy) < 6) setSize(n => (n + 1) % 4);
      setHint(false);
    },
  }));

  // Rotated the phone: put it back in its corner so it can't end up off screen.
  useEffect(() => {
    Animated.spring(pos, { toValue: { x: 0, y: 0 }, useNativeDriver: false }).start();
  }, [sw, sh, pos]);

  useEffect(() => {
    Animated.spring(enter, { toValue: 1, friction: 6, tension: 90, useNativeDriver: true }).start();
    const p = Animated.loop(Animated.timing(pulse, { toValue: 1, duration: 1400, easing: Easing.out(Easing.quad), useNativeDriver: true }));
    p.start();
    const t = setTimeout(() => setHint(false), 3500);
    return () => { p.stop(); clearTimeout(t); };
  }, [enter, pulse]);

  // Walk cycle only while moving (bouncy on foot, a light rumble in a car).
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

  const view = viewFor(mode, speed);
  useEffect(() => {
    map.current?.animateCamera({ center: at, heading: heading ?? 0, pitch: view.pitch, zoom: view.zoom }, { duration: 900 });
  }, [at, heading, view.pitch, view.zoom, size]);

  const scale = tucked ? 0.8 : [0.75, 0.95, 1.15][size];
  const lift = (mode === 'car' ? 2 : 6) * scale;

  return (
    <Animated.View {...pan.panHandlers}
      style={[st.box, { width: box.w, height: box.h, borderRadius: tucked ? TUCKED / 2 : 14, opacity: enter,
        transform: [...pos.getTranslateTransform(), { scale: enter.interpolate({ inputRange: [0, 1], outputRange: [0.6, 1] }) }] }]}>
      {!tucked ? (
        <MapView ref={map} style={StyleSheet.absoluteFill} mapType="mutedStandard" pointerEvents="none"
          initialCamera={{ center: at, heading: heading ?? 0, pitch: view.pitch, zoom: view.zoom, altitude: 250 }}
          scrollEnabled={false} zoomEnabled={false} rotateEnabled={false} pitchEnabled={false}
          showsPointsOfInterests={false} showsCompass={false} showsScale={false} toolbarEnabled={false}>
          {trail.length > 1 ? <Polyline coordinates={trail} strokeColor="#ff453a" strokeWidth={size === 0 ? 3 : 4} lineCap="round" /> : null}
        </MapView>
      ) : null}

      <View style={st.center} pointerEvents="none">
        {!tucked ? (
          <View style={[st.cone, { top: box.h / 2 - 50 * scale, borderLeftWidth: 24 * scale, borderRightWidth: 24 * scale, borderBottomWidth: 46 * scale }]} />
        ) : null}
        <Animated.View style={[st.pulse, { width: 40 * scale, height: 40 * scale, borderRadius: 20 * scale,
          opacity: pulse.interpolate({ inputRange: [0, 1], outputRange: [0.55, 0] }),
          transform: [{ scale: pulse.interpolate({ inputRange: [0, 1], outputRange: [0.5, 1.9] }) }] }]} />
        <Animated.Text style={{ fontSize: 26 * scale, transform: [{ translateY: bob.interpolate({ inputRange: [0, 1], outputRange: [0, -lift] }) }] }}>
          {CHAR[mode] ?? '\u{1F6B6}'}
        </Animated.Text>
      </View>

      {!tucked && size > 0 ? (
        <View style={st.badge} pointerEvents="none"><View style={st.rec} /><Text style={st.badgeText}>{heading == null ? 'start moving' : 'live'}</Text></View>
      ) : null}
      {hint && !tucked ? <View style={st.tip} pointerEvents="none"><Text style={st.tipText}>tap: size {'·'} drag: move</Text></View> : null}
    </Animated.View>
  );
}

const st = StyleSheet.create({
  box: { position: 'absolute', left: 16, bottom: 104, overflow: 'hidden', borderWidth: 2, borderColor: 'rgba(255,255,255,0.85)', backgroundColor: 'rgba(30,30,30,0.85)' },
  center: { position: 'absolute', left: 0, right: 0, top: 0, bottom: 0, alignItems: 'center', justifyContent: 'center' },
  cone: { position: 'absolute', width: 0, height: 0, borderLeftColor: 'transparent', borderRightColor: 'transparent', borderBottomColor: 'rgba(66,153,255,0.35)' },
  pulse: { position: 'absolute', backgroundColor: '#4299ff' },
  badge: { position: 'absolute', top: 5, left: 5, flexDirection: 'row', alignItems: 'center', gap: 4,
    backgroundColor: 'rgba(0,0,0,0.6)', borderRadius: 999, paddingHorizontal: 7, paddingVertical: 2 },
  rec: { width: 6, height: 6, borderRadius: 3, backgroundColor: '#ff3b30' },
  badgeText: { color: '#fff', fontSize: 10, fontWeight: '700' },
  tip: { position: 'absolute', bottom: 4, alignSelf: 'center', backgroundColor: 'rgba(0,0,0,0.65)', borderRadius: 6, paddingHorizontal: 5, paddingVertical: 1 },
  tipText: { color: '#fff', fontSize: 9, fontWeight: '600' },
});
