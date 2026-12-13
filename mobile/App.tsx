import { useEffect, useState } from 'react';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import * as ScreenOrientation from 'expo-screen-orientation';
import PickScreen from './src/PickScreen';
import CaseScreen from './src/CaseScreen';
import { C } from './src/theme';

export default function App() {
  const [caseId, setCaseId] = useState<string | null>(null);

  useEffect(() => {
    ScreenOrientation.lockAsync(ScreenOrientation.OrientationLock.LANDSCAPE).catch(() => {});
  }, []);

  return (
    <SafeAreaProvider>
      <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }}>
        <StatusBar style="light" />
        {caseId ? <CaseScreen id={caseId} back={() => setCaseId(null)} /> : <PickScreen openCase={setCaseId} />}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
