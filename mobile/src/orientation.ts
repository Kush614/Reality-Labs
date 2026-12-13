// Portrait for menus (dashboard, rewards, bounties, upload); landscape only where 16:9 video needs it
// (recording, scrubbing a clip, the predicted-vs-real result).
import { useEffect } from 'react';
import * as ScreenOrientation from 'expo-screen-orientation';

export function useOrientation(o: 'portrait' | 'landscape') {
  useEffect(() => {
    ScreenOrientation.lockAsync(
      o === 'portrait' ? ScreenOrientation.OrientationLock.PORTRAIT_UP : ScreenOrientation.OrientationLock.LANDSCAPE,
    ).catch(() => {});
  }, [o]);
}
