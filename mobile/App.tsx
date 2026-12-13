import { useCallback, useEffect, useState } from 'react';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import * as ScreenOrientation from 'expo-screen-orientation';
import PickScreen from './src/PickScreen';
import CaseScreen from './src/CaseScreen';
import RecordScreen, { Recorded } from './src/RecordScreen';
import EarningsScreen from './src/EarningsScreen';
import HelpChat from './src/HelpChat';
import type { Bounty } from './src/api';

type Screen = 'home' | 'record' | 'earnings' | 'case';

export default function App() {
  const [screen, setScreen] = useState<Screen>('home');
  const [caseId, setCaseId] = useState<string | null>(null);
  const [recorded, setRecorded] = useState<Recorded | null>(null);
  const [help, setHelp] = useState(false);
  const [bounty, setBounty] = useState<Bounty | null>(null);
  const openRecord = useCallback((b?: Bounty) => { setBounty(b ?? null); setScreen('record'); }, []);

  useEffect(() => {
    ScreenOrientation.lockAsync(ScreenOrientation.OrientationLock.LANDSCAPE).catch(() => {});
  }, []);

  const openCase = useCallback((id: string) => { setCaseId(id); setScreen('case'); }, []);
  const clearRecorded = useCallback(() => setRecorded(null), []);
  const home = useCallback(() => setScreen('home'), []);

  let body;
  if (screen === 'case' && caseId) body = <CaseScreen id={caseId} back={home} />;
  else if (screen === 'record') {
    body = <RecordScreen bounty={bounty} done={r => { setRecorded(r); setScreen('home'); }} cancel={home} openHelp={() => setHelp(true)} />;
  } else if (screen === 'earnings') {
    body = <EarningsScreen back={home} openCase={openCase} record={() => openRecord()} />;
  } else {
    body = (
      <PickScreen openCase={openCase} recorded={recorded} clearRecorded={clearRecorded}
        openRecord={openRecord} openEarnings={() => setScreen('earnings')} openHelp={() => setHelp(true)} />
    );
  }

  return (
    <SafeAreaProvider>
      <SafeAreaView style={{ flex: 1, backgroundColor: '#000' }} edges={['left', 'right']}>
        <StatusBar style="light" />
        {body}
        <HelpChat visible={help} close={() => setHelp(false)} />
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
